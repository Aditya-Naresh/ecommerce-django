from dataclasses import dataclass
from decimal import Decimal

from django.db import models, transaction
from django.db.models import Sum

from accounts.models import Account
from core.models import ShopSettings
from coupon.models import Coupon
from store.models import Product, Variation

TWO_PLACES = Decimal("0.01")


@dataclass(frozen=True)
class CartTotals:
    """Price breakdown of a set of cart items."""

    subtotal: Decimal
    tax: Decimal
    discount: Decimal
    quantity: int

    @property
    def grand_total(self) -> Decimal:
        return max(self.subtotal + self.tax - self.discount, Decimal(0))

    @classmethod
    def for_items(cls, items, coupon=None):
        subtotal = sum((item.sub_total() for item in items), Decimal(0))
        tax = (subtotal * ShopSettings.load().tax_rate_percent / 100).quantize(TWO_PLACES)
        discount = Decimal(0)
        if coupon is not None and coupon.is_applicable_to(subtotal + tax):
            discount = Decimal(coupon.discount_price)
        return cls(
            subtotal=subtotal.quantize(TWO_PLACES),
            tax=tax,
            discount=discount,
            quantity=sum(item.quantity for item in items),
        )


def session_key(request) -> str:
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


class CartManager(models.Manager):
    def for_session(self, request, create=False):
        key = session_key(request)
        if create:
            return self.get_or_create(cart_id=key)[0]
        return self.filter(cart_id=key).first()

    def item_count_for(self, request) -> int:
        return CartItem.objects.for_request(request).aggregate(n=Sum("quantity"))["n"] or 0


class Cart(models.Model):
    """An anonymous (session) cart. Logged-in users' items are keyed by user."""

    cart_id = models.CharField(max_length=250, blank=True, db_index=True)
    date_added = models.DateField(auto_now_add=True)
    coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, null=True, blank=True)

    objects = CartManager()

    def __str__(self) -> str:
        return self.cart_id


class CartItemQuerySet(models.QuerySet):
    def for_request(self, request):
        """Items in the current visitor's cart (by user, or by session)."""
        if request.user.is_authenticated:
            qs = self.filter(user=request.user)
        else:
            key = request.session.session_key
            if not key:
                return self.none()
            qs = self.filter(cart__cart_id=key, user__isnull=True)
        return qs.filter(is_active=True).select_related(
            "product__brand", "variation__color", "variation__size", "variation__product"
        )

    def totals(self, coupon=None) -> CartTotals:
        return CartTotals.for_items(list(self), coupon)

    @transaction.atomic
    def add(self, request, variation: Variation, quantity: int = 1) -> "CartItem":
        """Add ``quantity`` of ``variation`` to the visitor's cart, capped at stock."""
        cart = Cart.objects.for_session(request, create=True)
        user = request.user if request.user.is_authenticated else None
        item = self.for_request(request).filter(variation=variation).first()
        if item is None:
            item = CartItem(cart=cart, user=user, product=variation.product, variation=variation, quantity=0)
        item.set_quantity(item.quantity + quantity)
        return item

    @transaction.atomic
    def merge_session_into_user(self, request, user):
        """On login, move the anonymous session cart into the user's cart."""
        key = request.session.session_key
        if not key:
            return
        for item in self.filter(cart__cart_id=key, user__isnull=True).select_related("variation"):
            existing = self.filter(user=user, variation=item.variation).first()
            if existing:
                existing.set_quantity(existing.quantity + item.quantity)
                item.delete()
            else:
                item.user = user
                item.save(update_fields=["user"])


class CartItem(models.Model):
    user = models.ForeignKey(Account, on_delete=models.CASCADE, null=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    variation = models.ForeignKey(Variation, on_delete=models.CASCADE, blank=True, null=True)
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, null=True)
    quantity = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)

    objects = CartItemQuerySet.as_manager()

    def __str__(self) -> str:
        return self.product.product_name

    @property
    def unit_price(self) -> Decimal:
        return self.variation.discounted_price or self.variation.price

    def sub_total(self) -> Decimal:
        return self.unit_price * self.quantity

    def set_quantity(self, quantity: int):
        """Clamp to 1..stock and save; a variation without stock removes the item."""
        stock = self.variation.quantity
        if stock < 1:
            if self.pk:
                self.delete()
            return
        self.quantity = max(1, min(int(quantity), stock))
        self.save()

    def decrement(self):
        if self.quantity > 1:
            self.quantity -= 1
            self.save(update_fields=["quantity"])
        else:
            self.delete()
