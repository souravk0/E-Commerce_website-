import random, uuid
from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from store.models import Product, User, Order, Line, now

# Five varieties per department, four options per variety. INR per unit.
catalog = {
    "Electronics": [
        ("🎧", "Headphones", 1499, "Studio|Bass|Wireless|Travel"),
        ("⌚", "Watch", 1999, "Active|Classic|Digital|Sport"),
        ("📷", "Camera", 4499, "Pocket|Instant|Mini|Action"),
        ("⌨️", "Keyboard", 999, "Compact|Mechanical|Wireless|Ergonomic"),
        ("🔊", "Speaker", 899, "Bluetooth|Desktop|Party|Portable"),
    ],
    "Clothing": [
        ("👕", "Tee", 399, "Ocean|Forest|Coral|Sand"),
        ("👖", "Jeans", 1099, "Straight|Tapered|Relaxed|Slim"),
        ("👗", "Dress", 899, "Summer|Linen|Floral|Midi"),
        ("🧥", "Jacket", 1499, "Rain|Denim|Winter|Fleece"),
        ("🧢", "Cap", 299, "Navy|Olive|Sky|Black"),
    ],
    "Books": [
        ("📘", "", 349, "The Last Lighthouse|Letters to June|Lost in Goa|River Tales"),
        ("📗", "", 449, "Everyday Botany|Urban Gardens|Monsoon Birds|Forest Walks"),
        ("📙", "", 599, "Learn Python|Practical SQL|React Basics|Neural Networks"),
        ("📕", "", 299, "Street Food|Spice Trails|Home Baking|Quick Dinners"),
        (
            "📚",
            "",
            799,
            "Poetry Box Set|Atlas Collection|Mystery Trilogy|Fairytale Set",
        ),
    ],
    "Groceries": [
        ("☕", "Coffee · 250g", 249, "Filter|Dark Roast|Arabica|Instant"),
        ("🍵", "Tea · 100g", 149, "Green|Assam|Masala|Mint"),
        ("🍫", "Chocolate · 80g", 99, "Milk|Almond|Dark|Hazelnut"),
        ("🍪", "Cookies · 200g", 89, "Oat|Butter|Choco Chip|Coconut"),
        ("🍚", "Rice · 1kg", 119, "Brown|Basmati|Red|Jasmine"),
    ],
    "Home": [
        ("🪴", "Planter", 299, "Clay|Stone|Hanging|Ceramic"),
        ("💡", "LED Bulb", 199, "Warm|Cool|Smart|RGB"),
        ("🪑", "Chair", 1499, "Oak|Desk|Folding|Bamboo"),
        ("🕯️", "Candle", 249, "Rose|Sea Salt|Vanilla|Jasmine"),
        ("🧺", "Basket", 399, "Laundry|Picnic|Wicker|Cotton"),
    ],
    "Care": [
        ("🧼", "Soap · 100g", 99, "Neem|Rose|Aloe|Honey"),
        ("🧴", "Lotion · 200ml", 249, "Cocoa|Shea|Coconut|Almond"),
        ("🪥", "Toothbrush", 89, "Soft|Bamboo|Kids|Flex"),
        ("💄", "Lip Balm", 169, "Cherry|Peach|Berry|Clear"),
        ("🪞", "Mirror", 349, "Pocket|Table|Travel|Vanity"),
    ],
    "Sports": [
        ("⚽", "Football", 699, "Junior|Match|Training|Pro"),
        ("🏏", "Cricket Bat", 999, "Junior|Willow|Practice|Club"),
        ("🏸", "Racket", 799, "Carbon|Speed|Alloy|Power"),
        ("👟", "Trainers", 1499, "Trail|Road|Court|Gym"),
        ("🥊", "Gloves", 599, "Boxing|Sparring|Bag|Fitness"),
    ],
}


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--samples", action="store_true")

    @transaction.atomic
    def handle(self, samples, **kw):
        products = []
        for j in range(20):
            for cat, rows in catalog.items():
                icon, n, price, options = rows[j % 5]
                name = (options.split("|")[j // 5] + " " + n).strip()
                products.append(
                    Product.objects.get_or_create(
                        name=name,
                        defaults=dict(
                            icon=icon, category=cat, price=price + 10 * (j // 5)
                        ),
                    )[0]
                )
        if settings.PUBLIC and (
            Order.objects.filter(status__in=["sample", "simulated", "test-paid"]).exists()
            or User.objects.filter(username__startswith="sample-", is_active=False).exists()
        ):
            raise CommandError("Use a clean public database")
        if not samples:
            return
        if settings.PUBLIC or User.objects.exists():
            raise CommandError("Samples require an empty local user table")
        rng = random.Random(33)
        for i in range(10):
            u = User.objects.create_user(f"sample-{i+1}", is_active=False)
            for k in range(4 + i):
                o = Order.objects.create(
                    user=u,
                    created=now() - timedelta(days=1 + 8 * k + 2 * i),
                    status="sample",
                    token=uuid.uuid4(),
                    address="Fictional",
                )
                picks = rng.sample(products, 2 + k % 3)
                if k % 3 == 0:
                    picks.extend([products[3], products[10]])
                for p in set(picks):
                    Line.objects.create(
                        order=o,
                        product=p,
                        price=p.price,
                        qty=2 if p.category == "Groceries" else 1,
                    )
