from decimal import Decimal

from django.db import models, transaction
from django.db.models import F
from django.utils import timezone

from accounts.models import Account
from core.utils import send_templated_email
from coupon.models import Coupon
from store.models import Product, Variation


class Payment(models.Model):
    PAYPAL = "PayPal"
    CASH_ON_DELIVERY = "Cash On Delivery"

    user = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True)
    transaction_id = models.CharField(max_length=100, blank=True, null=True)
    payment_id = models.CharField(max_length=100, blank=True, null=True)
    payment_method = models.CharField(max_length=100)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    status = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.payment_method} ({self.status})"

    @property
    def is_paypal(self):
        return self.payment_method == self.PAYPAL


class OrderQuerySet(models.QuerySet):
    def placed(self):
        return self.filter(is_ordered=True)

    def for_user(self, user):
        return self.filter(user=user)

    def with_status(self, status):
        return self.filter(status=status)


class Order(models.Model):
    NEW, SHIPPED, CANCELLED, DELIVERED = "New", "Shipped", "Cancelled", "Delivered"
    STATUS = [(s, s) for s in (NEW, SHIPPED, CANCELLED, DELIVERED)]

    user = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True)
    payment = models.ForeignKey(Payment, on_delete=models.SET_NULL, blank=True, null=True)
    order_number = models.CharField(max_length=20, db_index=True)
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    phone = models.CharField(max_length=15)
    email = models.EmailField(max_length=50)
    address_line_1 = models.CharField(max_length=50)
    address_line_2 = models.CharField(max_length=50, blank=True)
    country = models.CharField(max_length=50)
    state = models.CharField(max_length=50)
    city = models.CharField(max_length=50)
    pincode = models.CharField(max_length=20, null=True, blank=True)
    order_note = models.CharField(max_length=100, blank=True)
    order_total = models.DecimalField(
        max_digits=12, decimal_places=2, help_text="Subtotal + tax, before coupon discount."
    )
    tax = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS, default=NEW)
    ip = models.CharField(blank=True, max_length=45)
    is_ordered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, null=True, blank=True)
    restock = models.BooleanField(default=False)
    is_refunded = models.BooleanField(default=False)

    objects = OrderQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.order_number or f"Order #{self.pk}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def full_address(self):
        return f"{self.address_line_1} {self.address_line_2}".strip()

    # Money -------------------------------------------------------------------
    @property
    def discount(self) -> Decimal:
        return Decimal(self.coupon.discount_price) if self.coupon else Decimal(0)

    @property
    def subtotal(self) -> Decimal:
        return self.order_total - self.tax

    @property
    def grand_total(self) -> Decimal:
        """What the customer pays."""
        return max(self.order_total - self.discount, Decimal(0))

    # Creation & payment ------------------------------------------------------
    @classmethod
    @transaction.atomic
    def create_from_cart(cls, *, user, billing: dict, cart_items, coupon=None, ip=""):
        """Create an unpaid order from the user's cart and billing details."""
        totals = cart_items.totals(coupon)
        applied_coupon = coupon if totals.discount else None
        order = cls.objects.create(
            user=user,
            tax=totals.tax,
            order_total=totals.subtotal + totals.tax,
            coupon=applied_coupon,
            ip=ip or "",
            **billing,
        )
        order.order_number = f"{timezone.localdate():%Y%m%d}{order.pk}"
        order.save(update_fields=["order_number"])
        return order

    @transaction.atomic
    def complete(self, payment: Payment, cart_items):
        """Attach ``payment``, copy cart lines to the order, reduce stock, clear the cart."""
        self.payment = payment
        self.is_ordered = True
        self.save(update_fields=["payment", "is_ordered", "updated_at"])

        for item in cart_items:
            OrderProduct.objects.create(
                order=self,
                payment=payment,
                user=self.user,
                product=item.product,
                variation=item.variation,
                quantity=item.quantity,
                product_price=item.unit_price,
                ordered=True,
            )
            Variation.objects.filter(pk=item.variation_id).update(
                quantity=models.Case(
                    models.When(quantity__gte=item.quantity, then=F("quantity") - item.quantity),
                    default=0,
                )
            )
        cart_items.delete()
        if self.coupon:
            self.coupon.mark_used()
        transaction.on_commit(self.send_confirmation_email)

    def pay(self, cart_items, *, method, status, transaction_id=None, payment_id=None):
        payment = Payment.objects.create(
            user=self.user,
            payment_method=method,
            status=status,
            transaction_id=transaction_id,
            payment_id=payment_id,
            amount_paid=self.grand_total,
        )
        self.complete(payment, cart_items)
        return payment

    # Status changes ----------------------------------------------------------
    @property
    def can_be_cancelled(self):
        return self.status in (self.NEW, self.SHIPPED)

    def cancel(self):
        if self.can_be_cancelled:
            self.status = self.CANCELLED
            self.save(update_fields=["status", "updated_at"])

    def ship(self):
        self.status = self.SHIPPED
        self.save(update_fields=["status", "updated_at"])
        if self.user is None or self.user.wants_email("shipping"):
            send_templated_email("Order Shipped", "orders/shipped_mail.html", {"order": self}, self.email)

    @transaction.atomic
    def restock_items(self):
        """Return the items of a cancelled order to stock (once)."""
        if self.restock:
            return
        for line in self.orderproduct_set.exclude(variation=None):
            Variation.objects.filter(pk=line.variation_id).update(quantity=F("quantity") + line.quantity)
        self.restock = True
        self.save(update_fields=["restock", "updated_at"])

    def mark_refunded(self):
        self.is_refunded = True
        self.save(update_fields=["is_refunded", "updated_at"])

    def send_confirmation_email(self):
        if self.user and self.user.wants_email("order"):
            send_templated_email(
                "Order Placed", "orders/order_received_email.html", {"user": self.user, "order": self}, self.user.email
            )

    def lines(self):
        return self.orderproduct_set.select_related("product", "variation__color", "variation__size")


class OrderProduct(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    payment = models.ForeignKey(Payment, on_delete=models.SET_NULL, blank=True, null=True)
    user = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    variation = models.ForeignKey(Variation, on_delete=models.SET_NULL, null=True, blank=True)
    quantity = models.PositiveIntegerField()
    product_price = models.DecimalField(max_digits=12, decimal_places=2)
    ordered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.product.product_name

    @property
    def line_total(self):
        return self.product_price * self.quantity
