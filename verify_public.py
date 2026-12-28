"""Check an empty, newly migrated deployment from inside its web container."""
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "market.settings")
import django

django.setup()
from django.conf import settings
from django.db import connection
from django.test import Client
from store.models import Order, User


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


require(settings.PUBLIC and not settings.STRIPE, "Expected public preview without Stripe")
require(not User.objects.exists() and not Order.objects.exists(), "Expected fresh database")
if settings.DATABASES["default"]["HOST"] != "db":
    with connection.cursor() as cursor:
        cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
        cipher = cursor.fetchone()
        require(cipher and cipher[1], "MySQL session is not encrypted")
        print("Database session cipher", cipher[1])

client = Client(HTTP_HOST=settings.HOST)
require(client.get("/").status_code == 301, "Missing HTTPS redirect")
response = client.get("/", HTTP_X_FORWARDED_PROTO="https")
require(response.status_code == 200, "Index failed")
require(response.has_header("Strict-Transport-Security"), "Missing HSTS")
require(response.cookies["csrftoken"]["secure"], "Insecure CSRF cookie")
require(settings.SESSION_COOKIE_SECURE and settings.SESSION_COOKIE_HTTPONLY, "Insecure session")
state = client.get("/api/state", secure=True).json()
require(len(state["products"]) == 140 and state["mode"] == "Unavailable", "Wrong catalog or payment mode")
require(client.get("/api/report", secure=True).status_code == 403, "Unprotected report")
print("Public preview preflight passed. Check the external HTTPS endpoint separately.")
