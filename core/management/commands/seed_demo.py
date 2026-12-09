"""Populate a local database with demo catalogue data and two logins.

    python manage.py seed_demo                # catalogue + logins
    python manage.py seed_demo --images       # also attach product photos (downloaded from the web)
    python manage.py seed_demo --skip-users   # catalogue only, no logins (use on a public site)

``DEMO_ADMIN_PASSWORD`` / ``DEMO_CUSTOMER_PASSWORD`` override the default login passwords.
"""

import os
import random
import urllib.request
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Account
from category.models import Category
from coupon.models import Coupon
from offers.models import CategoryOffer, ProductOffer
from store.models import Brand, Color, Product, Size, Variation

ADMIN = ("admin@example.com", os.environ.get("DEMO_ADMIN_PASSWORD") or "admin12345")
CUSTOMER = ("customer@example.com", os.environ.get("DEMO_CUSTOMER_PASSWORD") or "customer12345")

# Free-to-use Unsplash photos (https://unsplash.com/license), one list per category.
_UNSPLASH = "https://images.unsplash.com/photo-{}?auto=format&fit=crop&w=800&h=800&q=80"
IMAGE_IDS = {
    "Shirts": ["1602810316693-3667c854239a", "1603252109612-24fa03d145c8", "1776838103951-993ff1ffc916", "1608147152875-b0eb0c53d491"],
    "T-Shirts": ["1620799139834-6b8f844fbe61", "1651761179569-4ba2aa054997", "1562157873-818bc0726f68", "1564584217132-2271feaeb3c5"],
    "Jeans": ["1714143164072-7646ef5cb24d", "1714143136385-c449be6760f6", "1603202577997-003d15cfc20b", "1714143136372-ddaf8b606da7"],
    "Jackets": ["1772985451338-6bbc32aeedf1", "1543076447-215ad9ba6923", "1611312449408-fcece27cdbb7"],
}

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

    def add_arguments(self, parser):
        parser.add_argument("--images", action="store_true", help="Download product photos and attach them.")
        parser.add_argument("--skip-users", action="store_true", help="Do not create the demo admin/customer logins.")

    def fetch_image(self, photo_id):
        request = urllib.request.Request(_UNSPLASH.format(photo_id), headers={"User-Agent": "seed-demo/1.0"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read()

    def attach_images(self):
        """Give each product without a photo one picture for its category (uploaded to Cloudinary if configured)."""
        cache = {}
        for cat_name, ids in IMAGE_IDS.items():
            products = Product.objects.filter(category__category_name=cat_name).order_by("id")
            for i, product in enumerate(products):
                if product.image:
                    continue
                photo_id = ids[i % len(ids)]
                try:
                    if photo_id not in cache:
                        cache[photo_id] = self.fetch_image(photo_id)
                    product.image = SimpleUploadedFile(f"{product.slug}.jpg", cache[photo_id], content_type="image/jpeg")
                    product.save()
                except Exception as exc:  # network or upload problem: keep going, the shop still works
                    self.stderr.write(f"Could not attach an image to {product.product_name}: {exc}")

    def handle(self, *args, **options):
        with transaction.atomic():
            self.seed(**options)
        if options["images"]:
            self.attach_images()

    def seed(self, **options):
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

        if options["skip_users"]:
            self.stdout.write(self.style.SUCCESS("Demo catalogue ready (no logins created).\n  Coupon:   WELCOME50 ($50 off orders over $500)"))
            return

        if not Account.objects.filter(email=ADMIN[0]).exists():
            Account.objects.create_superuser("Admin", "User", ADMIN[0], ADMIN[0], ADMIN[1])
        if not Account.objects.filter(email=CUSTOMER[0]).exists():
            user = Account.objects.create_user("Demo", "Customer", CUSTOMER[0], CUSTOMER[0], CUSTOMER[1])
            user.activate()

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready.\n  Admin:    {ADMIN[0]}  (shop admin at /admin/, Django admin at /dj-admin/)\n"
            f"  Customer: {CUSTOMER[0]}\n  Coupon:   WELCOME50 ($50 off orders over $500)"
        ))
