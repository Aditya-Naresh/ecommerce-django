import logging

from django import forms
from django.contrib import auth
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password

from core.forms import BootstrapFormMixin

from .models import Account, UserProfile

logger = logging.getLogger(__name__)


class RegistrationForm(BootstrapFormMixin, forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput(attrs={"placeholder": "Enter Password"}))
    confirm_password = forms.CharField(widget=forms.PasswordInput(attrs={"placeholder": "Confirm Password"}))

    class Meta:
        model = Account
        fields = ["first_name", "last_name", "phone_number", "email"]
        widgets = {
            "first_name": forms.TextInput(attrs={"placeholder": "First name"}),
            "last_name": forms.TextInput(attrs={"placeholder": "Last name"}),
            "phone_number": forms.TextInput(attrs={"placeholder": "Phone number"}),
            "email": forms.EmailInput(attrs={"placeholder": "Email address"}),
        }

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        if password and password != cleaned.get("confirm_password"):
            self.add_error("confirm_password", "Passwords do not match.")
        elif password:
            try:
                validate_password(password, Account(email=cleaned.get("email", ""),
                                                    first_name=cleaned.get("first_name", "")))
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    def register(self, referral_code=None) -> Account:
        data = self.cleaned_data
        return Account.objects.register(
            first_name=data["first_name"],
            last_name=data["last_name"],
            email=data["email"],
            phone_number=data["phone_number"],
            password=data["password"],
            referral_code=referral_code,
        )


class LoginForm(BootstrapFormMixin, forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"placeholder": "Email address", "autofocus": True}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"placeholder": "Password"}))

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        email, password = cleaned.get("email"), cleaned.get("password")
        if email and password:
            account = Account.objects.filter(email__iexact=email).first()
            if account and account.is_blocked:
                raise forms.ValidationError("This account has been blocked.")
            if account and not account.is_active and account.check_password(password):
                try:
                    account.send_activation_email()
                except Exception:
                    logger.exception("Could not send the activation e-mail to %s", account.email)
                    raise forms.ValidationError(
                        "Please verify your e-mail address before logging in. "
                        "We could not send a new link right now; try again later."
                    )
                raise forms.ValidationError(
                    "Please verify your e-mail address before logging in. We have sent you a new activation link."
                )
            self.user = auth.authenticate(self.request, email=email, password=password)
            if self.user is None:
                raise forms.ValidationError("Invalid e-mail or password.")
        return cleaned


class ForgotPasswordForm(BootstrapFormMixin, forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"placeholder": "Email address"}))

    def send_reset_email(self):
        user = Account.objects.filter(email__iexact=self.cleaned_data["email"]).first()
        if user:
            user.send_password_reset_email()


class ResetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    pass


class ChangePasswordForm(BootstrapFormMixin, PasswordChangeForm):
    pass


class UserForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Account
        fields = ("first_name", "last_name", "phone_number")


class UserProfileForm(BootstrapFormMixin, forms.ModelForm):
    profile_picture = forms.ImageField(
        required=False, error_messages={"invalid": "Image files only"}, widget=forms.FileInput
    )

    class Meta:
        model = UserProfile
        fields = ("address_line_1", "address_line_2", "city", "state", "country", "profile_picture", "pincode")


class NotificationSettingsForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("email_order_updates", "email_shipping_updates")
        widgets = {
            "email_order_updates": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            "email_shipping_updates": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
        }


class DeleteAccountForm(BootstrapFormMixin, forms.Form):
    password = forms.CharField(
        label="Confirm with your password", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"})
    )
    confirm = forms.BooleanField(label="I understand this permanently deletes my account.")

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("Incorrect password.")
        return password
