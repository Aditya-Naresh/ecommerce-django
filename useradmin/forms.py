from django import forms

from accounts.models import Account
from category.models import Category
from core.forms import BootstrapFormMixin
from core.models import ShopSettings
from coupon.models import Coupon
from offers.models import CategoryOffer, ProductOffer
from store.models import Brand, Color, Images, Product, Size, Variation


class AdminForm(BootstrapFormMixin, forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput(attrs={"placeholder": "Enter Password"}))
    confirm_password = forms.CharField(widget=forms.PasswordInput(attrs={"placeholder": "Confirm Password"}))

    class Meta:
        model = Account
        fields = ["first_name", "last_name", "phone_number", "email"]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") != cleaned.get("confirm_password"):
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned

    def save(self, commit=True):
        data = self.cleaned_data
        return Account.objects.create_superuser(
            first_name=data["first_name"], last_name=data["last_name"], email=data["email"],
            username=data["email"], password=data["password"], phone_number=data["phone_number"],
        )


class CategoryForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["category_name", "cat_image", "offer"]


class BrandForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Brand
        fields = ["brand_name", "image"]


class VariationForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Variation
        fields = ("product", "color", "size", "image_id", "quantity", "price", "is_active")

    def clean(self):
        cleaned = super().clean()
        duplicate = Variation.objects.filter(
            product=cleaned.get("product"), color=cleaned.get("color"), size=cleaned.get("size")
        ).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise forms.ValidationError("A variation with this product, color and size already exists.")
        return cleaned


class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleImageInput(attrs={"multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        if isinstance(data, (list, tuple)):
            return [super(MultipleImageField, self).clean(d, initial) for d in data]
        return [super().clean(data, initial)] if data else []


class ProductForm(BootstrapFormMixin, forms.ModelForm):
    gallery = MultipleImageField(required=False, label="Gallery images")

    class Meta:
        model = Product
        fields = ("product_name", "description", "image", "is_available", "brand", "category", "offer", "is_featured")

    def save(self, commit=True):
        product = super().save(commit)
        for upload in self.cleaned_data.get("gallery") or []:
            Images.objects.create(product=product, image=upload)
        return product


class ProductOfferForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = ProductOffer
        fields = ["offer_name", "offer_type", "discount_rate"]


class CategoryOfferForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = CategoryOffer
        fields = ["offer_name", "offer_type", "discount_rate"]


class CouponForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Coupon
        fields = ["code", "discount_price", "minimum_amount", "is_expired"]


class ColorForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Color
        fields = ["name", "code"]
        widgets = {"code": forms.TextInput(attrs={"type": "color"})}


class SizeForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Size
        fields = ["name"]


class ShopSettingsForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = ShopSettings
        fields = ["store_name", "contact_email", "contact_phone", "address", "tax_rate_percent", "coupon_minimum_amount"]
