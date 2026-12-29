from django.db import models as m
from django.contrib.auth.models import User
from django.utils.timezone import now


class Product(m.Model):
    name = m.CharField(max_length=100, unique=True)
    category = m.CharField(max_length=30)
    icon = m.CharField(max_length=12)
    price = m.PositiveIntegerField()
    stock = m.PositiveIntegerField(default=40)


class Order(m.Model):
    user = m.ForeignKey(User, on_delete=m.PROTECT)
    created = m.DateTimeField(default=now)
    status = m.CharField(max_length=20, default="pending")
    token = m.UUIDField(unique=True)
    address = m.CharField(max_length=300)
    session = m.CharField(max_length=255, null=True, unique=True)

    @property
    def total(self):
        return sum(l.price * l.qty for l in self.lines.all())


class Line(m.Model):
    order = m.ForeignKey(Order, on_delete=m.CASCADE, related_name="lines")
    product = m.ForeignKey(Product, on_delete=m.PROTECT)
    qty = m.PositiveIntegerField()
    price = m.PositiveIntegerField()


class Attempt(m.Model):
    key = m.CharField(max_length=64, unique=True)
    count = m.PositiveIntegerField(default=1)
    window = m.IntegerField()
