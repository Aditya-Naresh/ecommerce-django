from decimal import Decimal

from django.core.cache import cache
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

CACHE_KEY = "shop_settings"


class ShopSettings(models.Model):
    """Shop-wide settings editable from the admin panel. Always a single row (pk=1)."""

    store_name = models.CharField(max_length=100, default="GreatKart")
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    tax_rate_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("2"),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Applied to the cart subtotal.",
    )
    coupon_minimum_amount = models.PositiveIntegerField(
        default=500, help_text="No coupon may require a smaller minimum order than this."
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = "shop settings"

    def __str__(self):
        return "Shop settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(CACHE_KEY)

    def delete(self, *args, **kwargs):
        pass  # the singleton cannot be deleted

    @classmethod
    def load(cls) -> "ShopSettings":
        obj = cache.get(CACHE_KEY)
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(CACHE_KEY, obj, 300)
        return obj
