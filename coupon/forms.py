from django import forms

from core.forms import BootstrapFormMixin

from .models import Coupon


class CouponForm(BootstrapFormMixin, forms.Form):
    code = forms.CharField(max_length=15, widget=forms.TextInput(attrs={"placeholder": "Coupon code"}))

    def clean_code(self):
        coupon = Coupon.objects.redeemable().filter(code__iexact=self.cleaned_data["code"].strip()).first()
        if coupon is None:
            raise forms.ValidationError("This coupon is invalid or has already been used.")
        self.coupon = coupon
        return coupon.code
