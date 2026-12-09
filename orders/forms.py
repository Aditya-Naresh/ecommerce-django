from django import forms

from addressbook.models import BILLING_FIELDS
from core.forms import BootstrapFormMixin

from .models import Order


class OrderForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Order
        fields = BILLING_FIELDS
        widgets = {"order_note": forms.Textarea(attrs={"rows": 2})}
