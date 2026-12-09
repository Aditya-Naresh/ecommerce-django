from decimal import Decimal

from core.fields import ImageField as CloudinaryField
from django.contrib.postgres.search import SearchVectorField
from django.db import models
from django.db.models import Avg, Count, Min, Q
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import slugify

from accounts.models import Account
from category.models import Category
from offers.models import ProductOffer


class Brand(models.Model):
    brand_name = models.CharField(max_length=200, unique=True)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    image = CloudinaryField("image", null=True, blank=True)

    class Meta:
        ordering = ["brand_name"]

    def __str__(self) -> str:
        return self.brand_name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.brand_name)
        super().save(*args, **kwargs)

    def get_url(self):
        return reverse("products_by_brand", args=[self.slug])

    @property
    def image_url(self):
        return self.image.url if self.image else ""


class ProductQuerySet(models.QuerySet):
    SORT_OPTIONS = {
        "price": "min_price",
        "-price": "-min_price",
        "name": "product_name",
        "-name": "-product_name",
        "newest": "-created_date",
    }

    def available(self):
        return self.filter(is_available=True)

    def with_listing_data(self):
        """Annotate what a product card needs, in one query."""
        return self.select_related("brand", "category").annotate(
            min_price=Min("variation__discounted_price", filter=Q(variation__is_active=True)),
            avg_rating=Avg("reviewrating__rating", filter=Q(reviewrating__status=True)),
            review_count=Count("reviewrating", filter=Q(reviewrating__status=True), distinct=True),
        )

    def search(self, keyword):
        """Full-text search via the configured backend; annotates ``search_rank``."""
        from store.search import get_backend

        return get_backend().search(self, keyword)

    def filtered(self, *, colors=(), sizes=(), categories=(), brands=(), min_price=None, max_price=None):
        qs = self
        variation_filter = Q(variation__is_active=True)
        if min_price not in (None, ""):
            variation_filter &= Q(variation__discounted_price__gte=min_price)
        if max_price not in (None, ""):
            variation_filter &= Q(variation__discounted_price__lte=max_price)
        if colors:
            variation_filter &= Q(variation__color__in=colors)
        if sizes:
            variation_filter &= Q(variation__size__in=sizes)
        qs = qs.filter(variation_filter)
        if categories:
            qs = qs.filter(category__in=categories)
        if brands:
            qs = qs.filter(brand__in=brands)
        return qs.distinct()

    def sorted_by(self, key, relevance=False):
        if key not in self.SORT_OPTIONS and relevance:
            return self.order_by("-search_rank", "id")
        return self.order_by(self.SORT_OPTIONS.get(key, "-created_date"), "id")


class Product(models.Model):
    product_name = models.CharField(max_length=200, unique=True)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    description = models.TextField(max_length=500, blank=True)
    image = CloudinaryField("image", blank=True)
    is_available = models.BooleanField(default=True)
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    created_date = models.DateTimeField(auto_now_add=True)
    modified_date = models.DateTimeField(auto_now=True)
    is_featured = models.BooleanField(default=False)
    offer = models.ForeignKey(ProductOffer, on_delete=models.SET_NULL, null=True, blank=True)
    # Postgres full-text document (name, brand, category, description); kept in sync by store.search.
    search_document = SearchVectorField(null=True, blank=True, editable=False)

    objects = ProductQuerySet.as_manager()

    def __str__(self) -> str:
        return self.product_name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.product_name)
        super().save(*args, **kwargs)
        # Offer or category may have changed: keep variation prices in sync.
        for variation in self.variation_set.select_related(
            "product__category__offer", "product__offer"
        ):
            variation.save(update_fields=["discounted_price"])

    def get_url(self):
        return reverse("product_detail", args=[self.brand.slug, self.slug])

    @property
    def image_url(self):
        return self.image.url if self.image else ""

    # Ratings ---------------------------------------------------------------
    def approved_reviews(self):
        return self.reviewrating_set.filter(status=True).select_related("user")

    def average_rating(self) -> float:
        if hasattr(self, "avg_rating"):
            return float(self.avg_rating or 0)
        return float(self.approved_reviews().aggregate(a=Avg("rating"))["a"] or 0)

    def rating_count(self) -> int:
        if hasattr(self, "review_count"):
            return self.review_count
        return self.approved_reviews().count()

    def can_be_reviewed_by(self, user) -> bool:
        """Only customers who received the product may review it."""
        return user.is_authenticated and self.orderproduct_set.filter(
            user=user, order__status="Delivered"
        ).exists()

    # Variations ------------------------------------------------------------
    def active_variations(self):
        return self.variation_set.filter(is_active=True).select_related("color", "size")

    def variation_data(self, variations=None):
        """JSON-serialisable variant matrix for the product page's picker."""
        return [
            {
                "color": v.color_id,
                "size": v.size_id,
                "size_name": v.size.name if v.size else "",
                "price": f"{v.discounted_price or v.price:.2f}",
                "original_price": f"{v.price:.2f}" if v.has_discount else None,
                "stock": v.quantity,
                "image_id": v.image_id or None,
            }
            for v in (variations if variations is not None else self.active_variations())
        ]

    def image_tag(self):
        return format_html('<img src="{}" height="50"/>', self.image_url) if self.image else ""


class Images(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    title = models.CharField(max_length=50, blank=True)
    image = CloudinaryField("image", blank=True, null=True)

    class Meta:
        verbose_name_plural = "Images"

    def __str__(self):
        return self.title or f"Image #{self.pk}"

    @property
    def image_url(self):
        return self.image.url if self.image else ""

    def image_tag(self):
        return format_html('<img src="{}" height="50"/>', self.image_url) if self.image else ""


class Color(models.Model):
    name = models.CharField(max_length=20)
    code = models.CharField(max_length=10, blank=True, null=True)

    def __str__(self) -> str:
        return self.name

    def color_tag(self):
        if not self.code:
            return ""
        return format_html('<span style="background-color:{};padding:0 1em">&nbsp;</span>', self.code)


class Size(models.Model):
    name = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return self.name


class Variation(models.Model):
    slug = models.SlugField(null=True, blank=True, max_length=200, unique=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    color = models.ForeignKey(Color, on_delete=models.CASCADE, blank=True, null=True)
    size = models.ForeignKey(Size, on_delete=models.CASCADE, blank=True, null=True)
    image_id = models.IntegerField(
        blank=True, null=True, default=0, help_text="ID of the product image shown for this variant."
    )
    quantity = models.PositiveIntegerField(default=1, help_text="Units in stock")
    price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)
    created_date = models.DateTimeField(auto_now=True)
    discounted_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.product} / {self.color or '-'} / {self.size or '-'}"

    @property
    def active_offer(self):
        """Category offers take precedence over product offers."""
        return self.product.category.offer or self.product.offer

    def calculate_discounted_price(self) -> Decimal:
        offer = self.active_offer
        return offer.apply_to(self.price) if offer else Decimal(self.price)

    @property
    def has_discount(self) -> bool:
        return self.discounted_price is not None and self.discounted_price < self.price

    def in_stock(self, quantity=1) -> bool:
        return self.is_active and self.quantity >= quantity

    def save(self, *args, **kwargs):
        self.slug = slugify(f"{self.product.product_name}-{self.color}-{self.size}")
        self.price = max(Decimal(self.price), Decimal(0))
        self.discounted_price = self.calculate_discounted_price()
        super().save(*args, **kwargs)

    @property
    def gallery_image(self):
        if not self.image_id:
            return None
        return Images.objects.filter(pk=self.image_id).first()

    def image(self):
        """URL of the variant's picture, falling back to the product image."""
        img = self.gallery_image
        return img.image_url if img and img.image else self.product.image_url

    def image_tag(self):
        url = self.image()
        return format_html('<img src="{}" height="50"/>', url) if url else ""


class ReviewRating(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    user = models.ForeignKey(Account, on_delete=models.CASCADE)
    subject = models.CharField(max_length=100, blank=True)
    review = models.TextField(max_length=500, blank=True)
    rating = models.FloatField()
    ip = models.CharField(max_length=45, blank=True)
    status = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="one_review_per_user_product")
        ]

    def __str__(self) -> str:
        return self.subject or f"Review #{self.pk}"
