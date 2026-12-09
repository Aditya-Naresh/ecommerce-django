from decimal import Decimal

from django.db import models

MINIMUM_ORDER_FLOOR = 500  # default; the live value is ShopSettings.coupon_minimum_amount


class CouponQuerySet(models.QuerySet):
    def redeemable(self):
        return self.filter(is_expired=False, is_used=False)


class Coupon(models.Model):
    code = models.CharField(max_length=15, unique=True)
    is_expired = models.BooleanField(default=False)
    discount_price = models.PositiveIntegerField(default=100)
    minimum_amount = models.PositiveIntegerField(default=MINIMUM_ORDER_FLOOR)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    objects = CouponQuerySet.as_manager()

    def __str__(self):
        return self.code

    def save(self, *args, **kwargs):
        from core.models import ShopSettings

        self.minimum_amount = max(self.minimum_amount, ShopSettings.load().coupon_minimum_amount)
        super().save(*args, **kwargs)

    @property
    def is_redeemable(self) -> bool:
        return not (self.is_expired or self.is_used)

    def is_applicable_to(self, amount) -> bool:
        return self.is_redeemable and Decimal(amount) > self.minimum_amount

    def mark_used(self):
        self.is_used = True
        self.save(update_fields=["is_used"])
