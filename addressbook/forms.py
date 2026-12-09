from django import forms

from core.forms import BootstrapFormMixin

from .models import BILLING_FIELDS, UserAddressBook


class UserAddressForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = UserAddressBook
        fields = BILLING_FIELDS
