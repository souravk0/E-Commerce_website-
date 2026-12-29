import json, re, time, uuid, hashlib, stripe
from django.conf import settings as cfg
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.cache import never_cache
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction, IntegrityError
from django.db.models import F
from .models import Order, Line, Product, User, Attempt
from .analytics import report


@ensure_csrf_cookie
def index(r):
    return HttpResponse(
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Baycart • Everyday market</title><link rel="stylesheet" href="/static/app.css"><div id="root"></div><script src="/static/app.js"></script></html>"""
    )


def error(msg="Check your details.", status=400):
    return JsonResponse({"error": msg}, status=status)


@transaction.atomic
def limited(r, action):
    ip = r.headers.get("X-Real-IP", "") if cfg.PUBLIC else r.META.get("REMOTE_ADDR", "")
    key = hashlib.sha256((ip + action).encode()).hexdigest()
    window = int(time.time() / 300)
    a, new = Attempt.objects.select_for_update().get_or_create(
        key=key, defaults={"window": window}
    )
    if not new:
        a.count = a.count + 1 if a.window == window else 1
        a.window = window
        a.save()
    return a.count > (30 if action == "checkout" else 12)


@never_cache
def api(r, action):
    u = r.user
    if r.method == "GET":
        if action == "state":
            return JsonResponse(
                dict(
                    user=u.get_username(),
                    staff=u.is_staff,
                    mode=(
                        "Stripe test"
                        if cfg.STRIPE
                        else "Unavailable" if cfg.PUBLIC else "Local simulation"
                    ),
                    products=list(Product.objects.order_by("id").values()),
                )
            )
        if action == "orders" and u.is_authenticated:
            return JsonResponse(
                dict(
                    orders=[
                        dict(
                            id=o.pk,
                            date=o.created.date(),
                            status=o.status,
                            total=o.total,
                            items=[
                                f"{l.qty} × {l.product.name}" for l in o.lines.all()
                            ],
                        )
                        for o in u.order_set.prefetch_related(
                            "lines__product"
                        ).order_by("-id")
                    ]
                )
            )
        if action == "report" and u.is_staff:
            source = r.GET.get("source", "paid")
            if source != "paid" and (
                cfg.PUBLIC or source not in {"sample", "simulated", "test-paid"}
            ):
                return error("Source unavailable", 403)
            return JsonResponse({**report(source), "local": not cfg.PUBLIC})
        return error("Access denied", 403)
    if (
        r.method != "POST"
        or r.content_type != "application/json"
        or len(r.body) > 10000
    ):
        return error()
    try:
        d = json.loads(r.body)
        if not isinstance(d, dict):
            return error()
        if action == "logout":
            logout(r)
        elif action in ("login", "signup", "checkout"):
            if limited(r, action):
                return error("Too many attempts. Try again in five minutes.", 429)
            if action == "checkout":
                if not u.is_authenticated:
                    return error("Sign in first", 403)
                return checkout(u, d)
            name, pw = d["name"], d["password"]
            if (
                not re.fullmatch("[a-zA-Z0-9_]{3,30}", name)
                or not isinstance(pw, str)
                or len(pw) > 128
            ):
                return error(
                    "Use 3–30 letters, numbers or underscores for your username."
                )
            if action == "signup":
                validate_password(pw, User(username=name))
                with transaction.atomic():
                    user = User.objects.create_user(name, password=pw)
            else:
                user = authenticate(r, username=name, password=pw)
            if not user:
                return error("Invalid login", 403)
            login(r, user)
        else:
            return error()
        return JsonResponse(dict(ok=True))
    except ValidationError as e:
        return error(e.messages[0])
    except IntegrityError:
        return error("Already registered or duplicate request.", 409)
    except (TypeError, KeyError, ValueError, AttributeError, RecursionError):
        return error()
    except stripe.StripeError:
        return error("Test gateway unavailable. Try again.", 502)


@transaction.atomic
def checkout(u, d):
    if cfg.PUBLIC and not cfg.STRIPE:
        return error("Test gateway offline", 503)
    token = uuid.UUID(str(d["token"]))
    cart, address = d["cart"], d["address"]
    if not isinstance(address, str) or not 10 <= len(address.strip()) <= 300:
        return error("Enter a delivery address.")
    if not isinstance(cart, dict) or not 1 <= len(cart) <= 40:
        return error()
    if any(
        not re.fullmatch("[1-9][0-9]{0,8}", k) or type(v) != int or not 1 <= v <= 10
        for k, v in cart.items()
    ):
        return error()
    old = Order.objects.filter(token=token, user=u).first()
    if old:
        return JsonResponse(
            dict(
                id=old.pk,
                status=old.status,
                url=(
                    stripe.checkout.Session.retrieve(
                        old.session, api_key=cfg.STRIPE
                    ).url
                    if old.status == "pending"
                    else None
                ),
            )
        )
    products = list(
        Product.objects.select_for_update().filter(pk__in=cart).order_by("pk")
    )
    if len(products) != len(cart) or any(p.stock < cart[str(p.pk)] for p in products):
        return error("Stock changed. Review your bag.", 409)
    o = Order.objects.create(
        user=u,
        address=address,
        token=token,
        status="pending" if cfg.STRIPE else "simulated",
    )
    for p in products:
        qty = cart[str(p.pk)]
        p.stock -= qty
        p.save(update_fields=["stock"])
        Line.objects.create(order=o, product=p, qty=qty, price=p.price)
    url = None
    if cfg.STRIPE:
        session = stripe.checkout.Session.create(
            api_key=cfg.STRIPE,
            idempotency_key=f"{u.pk}-{token}",
            mode="payment",
            payment_method_types=["card"],
            success_url=cfg.ORIGIN + "/?orders",
            cancel_url=cfg.ORIGIN + "/?cancel",
            metadata={"token": str(token)},
            line_items=[
                dict(
                    price_data=dict(
                        currency="inr",
                        unit_amount=o.total * 100,
                        product_data=dict(name="Baycart test basket"),
                    ),
                    quantity=1,
                )
            ],
        )
        o.session = session.id
        o.save()
        url = session.url
    return JsonResponse(dict(id=o.pk, status=o.status, url=url))


@csrf_exempt
@transaction.atomic
def webhook(r):
    if not cfg.STRIPE or r.method != "POST":
        return error()
    try:
        event = stripe.Webhook.construct_event(
            r.body, r.headers.get("Stripe-Signature", ""), cfg.WEBHOOK
        )
    except (ValueError, stripe.SignatureVerificationError):
        return error()
    if event["livemode"]:
        return error()
    if event["type"] not in ("checkout.session.completed", "checkout.session.expired"):
        return HttpResponse()
    s = event["data"]["object"]
    o = Order.objects.select_for_update().filter(session=s["id"]).first()
    if not o or s["metadata"]["token"] != str(o.token):
        return error()
    if o.status != "pending":
        return HttpResponse()
    if event["type"].endswith("expired"):
        for line in o.lines.order_by("product_id"):
            Product.objects.filter(pk=line.product_id).update(
                stock=F("stock") + line.qty
            )
        o.status = "expired"
    else:
        if (
            s["payment_status"] != "paid"
            or s["currency"] != "inr"
            or s["amount_total"] != o.total * 100
        ):
            return error()
        o.status = "test-paid"
    o.save()
    return HttpResponse()
