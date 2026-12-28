import uuid, json, time, hmac
from unittest.mock import patch
from types import SimpleNamespace
from django.test import TestCase, Client, override_settings
from django.core.management import call_command
from .models import Product, User, Order
from .forecast import forecast


@override_settings(PUBLIC=False, STRIPE="")
class Journeys(TestCase):
    def setUp(self):
        self.p = Product.objects.create(
            name="tea", category="food", icon="T", price=199, stock=2
        )
        self.d = dict(
            address="Fictional road",
            cart={str(self.p.id): 2},
            token=str(uuid.uuid4()),
            total=1,
        )
        self.creds = dict(name="shop_test", password=uuid.uuid4().hex)

    def post(self, a, d=None):
        return self.client.post(
            "/api/" + a, self.d if d is None else d, content_type="application/json"
        )

    def signup(self):
        self.assertEqual(self.post("signup", self.creds).status_code, 200)

    def test_auth(self):
        self.assertEqual(
            Client(enforce_csrf_checks=True)
            .post("/api/signup", self.creds, content_type="application/json")
            .status_code,
            403,
        )
        self.assertEqual(self.post("checkout").status_code, 403)
        self.signup()
        self.assertNotEqual(User.objects.get().password, self.creds["password"])
        self.assertEqual(self.client.get("/api/report").status_code, 403)
        self.post("logout")
        self.assertEqual(self.client.get("/api/orders").status_code, 403)
        self.assertEqual(self.post("login", self.creds).status_code, 200)

    def test_checkout(self):
        self.signup()
        for qty in (0, -1, True, 1.5, 11, 3):
            self.assertGreaterEqual(
                self.post(
                    "checkout", dict(self.d, cart={str(self.p.id): qty})
                ).status_code,
                400,
            )
        for _ in range(2):
            self.assertEqual(self.post("checkout").status_code, 200)
        self.assertEqual(Order.objects.get().total, 398)
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock, 0)
        self.client.force_login(User.objects.create_user("another"))
        self.assertEqual(self.client.get("/api/orders").json()["orders"], [])

    def test_limits(self):
        for _ in range(13):
            r = self.post("login", self.creds)
        self.assertEqual(r.status_code, 429)

    @override_settings(STRIPE="sk_test_mock", WEBHOOK="mock")
    @patch(
        "stripe.checkout.Session.create",
        return_value=SimpleNamespace(id="cs_test", url="https://example.invalid"),
    )
    def test_webhook(self, mock):
        self.signup()
        self.assertEqual(self.post("checkout").status_code, 200)
        self.assertEqual(
            self.client.post(
                "/stripe", b"{}", content_type="application/json"
            ).status_code,
            400,
        )

        def event(kind, amount):
            payload = json.dumps(
                dict(
                    object="event",
                    livemode=False,
                    type="checkout.session." + kind,
                    data=dict(
                        object=dict(
                            id="cs_test",
                            metadata=dict(token=self.d["token"]),
                            currency="inr",
                            amount_total=amount,
                            payment_status="paid",
                        )
                    ),
                )
            )
            t = int(time.time())
            digest = hmac.digest(b"mock", f"{t}.{payload}".encode(), "sha256").hex()
            return self.client.post(
                "/stripe",
                payload,
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE=f"t={t},v1={digest}",
            ).status_code

        self.assertEqual(event("completed", 1), 400)
        for _ in range(2):
            self.assertEqual(event("completed", 39800), 200)
        self.assertEqual(Order.objects.get().status, "test-paid")
        self.assertEqual(event("expired", 0), 200)
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock, 0)

    def test_catalog(self):
        self.p.delete()
        call_command("catalog", samples=True)
        self.assertEqual(Product.objects.count(), 140)
        self.assertEqual(User.objects.filter(is_active=False).count(), 10)
        self.assertFalse(User.objects.first().has_usable_password())
        self.client.force_login(User.objects.create_user("staff", is_staff=True))
        d = self.client.get("/api/report").json()
        self.assertEqual(d["orders"], 0)
        self.assertIsNone(d["ann"])
        with override_settings(PUBLIC=True):
            self.assertEqual(
                self.client.get("/api/report?source=sample").status_code, 403
            )
        d = self.client.get("/api/report?source=sample").json()
        self.assertEqual(d["orders"], 85)
        self.assertEqual(len(d["segments"]), 3)
        self.assertTrue(d["rules"])
        self.assertEqual(d["ann"]["test"], 15)

    def test_paid_history_isolation(self):
        from .models import Line
        from django.utils.timezone import now
        from datetime import timedelta

        u = User.objects.create_user("analyst", is_staff=True)
        self.client.force_login(u)
        start = now() - timedelta(days=60)
        for i, status in enumerate(
            ["paid"] * 51 + ["test-paid", "simulated", "pending", "expired", "sample"]
        ):
            o = Order.objects.create(
                user=u,
                status=status,
                token=uuid.uuid4(),
                address="Fixture only",
                created=start + timedelta(days=i),
            )
            Line.objects.create(order=o, product=self.p, qty=1, price=100 + i)
        d = self.client.get("/api/report").json()
        self.assertEqual(d["orders"], 51)
        self.assertEqual(d["total"], 6375)
        self.assertEqual(d["ann"]["train"], 40)
        self.assertEqual(d["ann"]["test"], 10)
        for source in ("simulated", "test-paid", "sample"):
            view = self.client.get("/api/report", {"source": source}).json()
            self.assertEqual(view["orders"], 1)
            self.assertIsNone(view["ann"])

    def test_boundary_ties(self):
        rows = [[min(i, 37), i, 1, i, 1, 100] for i in range(50)]
        result = forecast(rows)
        self.assertEqual(result["train"], 37)
        self.assertEqual(result["test"], 13)
        self.assertIsNone(forecast([[1] * 6] * 50))


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.test import TransactionTestCase
from django.db import connections
from .views import checkout


@override_settings(PUBLIC=False, STRIPE="")
class Race(TransactionTestCase):
    def test_last_unit(self):
        p = Product.objects.create(
            name="last", category="food", icon="T", stock=1, price=99
        )
        users = [User.objects.create_user(name) for name in ("first", "second")]
        barrier = Barrier(2)

        def buy(user):
            try:
                barrier.wait(timeout=5)
                return checkout(
                    user,
                    dict(
                        cart={str(p.pk): 1},
                        address="Mock test lane",
                        token=str(uuid.uuid4()),
                    ),
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(buy, users)), [200, 409])
        self.assertEqual(Order.objects.count(), 1)
        p.refresh_from_db()
        self.assertEqual(p.stock, 0)
