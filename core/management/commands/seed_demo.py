"""Populate a local database with demo catalogue data and two logins.

    python manage.py seed_demo
"""

import random
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Account
from category.models import Category
from coupon.models import Coupon
from offers.models import CategoryOffer, ProductOffer
from store.models import Brand, Color, Product, Size, Variation

ADMIN = ("admin@example.com", "admin12345")
CUSTOMER = ("customer@example.com", "customer12345")

CATALOGUE = {
    "Shirts": ["Oxford Button-Down", "Linen Summer Shirt", "Flannel Check Shirt", "Denim Work Shirt"],
    "T-Shirts": ["Essential Crew Tee", "Graphic Print Tee", "Pocket V-Neck", "Organic Cotton Tee"],
    "Jeans": ["Slim Fit Jeans", "Relaxed Straight Jeans", "Tapered Stretch Jeans"],
    "Jackets": ["Classic Denim Jacket", "Quilted Puffer", "Lightweight Windbreaker"],
}
BRANDS = ["Northwind", "Urban Thread", "Coastline", "Ironwood"]
COLORS = [("Black", "#1f2328"), ("White", "#f5f5f5"), ("Navy", "#1f3a68"), ("Olive", "#6b7a3a"), ("Red", "#c0392b")]
SIZES = ["S", "M", "L", "XL"]


class Command(BaseCommand):
    help = "Create demo categories, brands, products, variations, a coupon and test users."

    @transaction.atomic
    def handle(self, *args, **options):
        rng = random.Random(42)
        colors = [Color.objects.get_or_create(name=n, defaults={"code": c})[0] for n, c in COLORS]
        sizes = [Size.objects.get_or_create(name=n)[0] for n in SIZES]
        brands = [Brand.objects.get_or_create(brand_name=n)[0] for n in BRANDS]

        winter = CategoryOffer.objects.get_or_create(
            offer_name="Winter sale", defaults={"offer_type": "PERCENT", "discount_rate": Decimal("20")}
        )[0]
        flat = ProductOffer.objects.get_or_create(
            offer_name="Flat $5 off", defaults={"offer_type": "FIXED", "discount_rate": Decimal("5")}
        )[0]

        for cat_name, names in CATALOGUE.items():
            category, _ = Category.objects.get_or_create(category_name=cat_name)
            if cat_name == "Jackets":
                category.offer = winter
                category.save()
            for i, name in enumerate(names):
                product, created = Product.objects.get_or_create(
                    product_name=name,
                    defaults={
                        "brand": brands[(i + len(cat_name)) % len(brands)],
                        "category": category,
                        "description": f"{name} by our in-house designers. Comfortable, durable and easy to care for.",
                        "is_featured": i < 2,
                        "offer": flat if i == 1 else None,
                    },
                )
                if not created:
                    continue
                base = Decimal(rng.choice([19, 29, 39, 49, 59, 79, 99]))
                for color in rng.sample(colors, 3):
                    for size in sizes:
                        Variation.objects.create(
                            product=product, color=color, size=size,
                            price=base + sizes.index(size) * 2, quantity=rng.randint(0, 15),
                        )

        Coupon.objects.get_or_create(code="WELCOME50", defaults={"discount_price": 50, "minimum_amount": 500})

        if not Account.objects.filter(email=ADMIN[0]).exists():
            Account.objects.create_superuser("Admin", "User", ADMIN[0], ADMIN[0], ADMIN[1])
        if not Account.objects.filter(email=CUSTOMER[0]).exists():
            user = Account.objects.create_user("Demo", "Customer", CUSTOMER[0], CUSTOMER[0], CUSTOMER[1])
            user.activate()

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready.\n  Admin:    {ADMIN[0]} / {ADMIN[1]}  (shop admin at /admin/, Django admin at /dj-admin/)\n"
            f"  Customer: {CUSTOMER[0]} / {CUSTOMER[1]}\n  Coupon:   WELCOME50 ($50 off orders over $500)"
        ))
