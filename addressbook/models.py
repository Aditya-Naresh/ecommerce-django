from django.db import models, transaction

from accounts.models import Account

BILLING_FIELDS = (
    "first_name", "last_name", "phone", "email", "address_line_1", "address_line_2",
    "country", "state", "city", "pincode", "order_note",
)


class UserAddressBook(models.Model):
    user = models.ForeignKey(Account, on_delete=models.CASCADE, null=True)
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
    status = models.BooleanField(default=False, help_text="Default address for checkout")

    class Meta:
        verbose_name = "Address"
        verbose_name_plural = "Address book"
        ordering = ["-status", "id"]

    def __str__(self):
        return f"{self.first_name} {self.last_name}, {self.city}"

    @transaction.atomic
    def make_default(self):
        UserAddressBook.objects.filter(user=self.user).exclude(pk=self.pk).update(status=False)
        self.status = True
        self.save(update_fields=["status"])

    def as_billing(self) -> dict:
        return {f: getattr(self, f) or "" for f in BILLING_FIELDS}
