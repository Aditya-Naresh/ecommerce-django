from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models

MAX_PERCENT_DISCOUNT = Decimal("80")


class Offer(models.Model):
    """A discount that can be attached to products or categories."""

    PERCENT = "PERCENT"
    FIXED = "FIXED"
    OFFER_TYPES = [(PERCENT, "Percentage Discount"), (FIXED, "Fixed Amount Discount")]

    offer_name = models.CharField(max_length=100)
    offer_type = models.CharField(max_length=10, choices=OFFER_TYPES)
    discount_rate = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return f"{self.offer_name} ({self.offer_type})"

    def clean(self):
        if self.discount_rate is None:
            return
        if self.discount_rate < 0:
            raise ValidationError({"discount_rate": "The discount rate cannot be negative."})
        if self.offer_type == self.PERCENT and self.discount_rate > MAX_PERCENT_DISCOUNT:
            raise ValidationError(
                {"discount_rate": f"A percentage discount cannot exceed {MAX_PERCENT_DISCOUNT}%."}
            )

    def save(self, *args, **kwargs):
        # Clamp as a last line of defence for writes that bypass form validation.
        self.discount_rate = max(Decimal(self.discount_rate), Decimal(0))
        if self.offer_type == self.PERCENT:
            self.discount_rate = min(self.discount_rate, MAX_PERCENT_DISCOUNT)
        super().save(*args, **kwargs)
        self.refresh_discounted_prices()

    def apply_to(self, price: Decimal) -> Decimal:
        """Return ``price`` after this offer, never below zero."""
        price = Decimal(price)
        if self.offer_type == self.PERCENT:
            price -= price * self.discount_rate / 100
        elif self.offer_type == self.FIXED:
            price -= self.discount_rate
        return max(price, Decimal(0)).quantize(Decimal("0.01"))

    def affected_variations(self):
        raise NotImplementedError

    def refresh_discounted_prices(self):
        """Recompute stored discounted prices of every variation this offer touches."""
        for variation in self.affected_variations():
            variation.save(update_fields=["discounted_price"])


class CategoryOffer(Offer):
    def affected_variations(self):
        from store.models import Variation

        return Variation.objects.filter(product__category__offer=self).select_related(
            "product__category__offer", "product__offer"
        )


class ProductOffer(Offer):
    def affected_variations(self):
        from store.models import Variation

        return Variation.objects.filter(product__offer=self).select_related(
            "product__category__offer", "product__offer"
        )
