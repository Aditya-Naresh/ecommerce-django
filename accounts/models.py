import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.contrib.auth.tokens import default_token_generator
from django.db import models, transaction
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from core.utils import send_templated_email


def generate_ref_code() -> str:
    return uuid.uuid4().hex[:12]


class AccountManager(BaseUserManager):
    def create_user(self, first_name, last_name, username, email, password=None, **extra):
        if not email:
            raise ValueError("User must have an email address")
        if not username:
            raise ValueError("User must have an username")
        user = self.model(
            email=self.normalize_email(email),
            username=username,
            first_name=first_name,
            last_name=last_name,
            **extra,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, first_name, last_name, email, username, password, **extra):
        extra.update(is_admin=True, is_active=True, is_staff=True, is_superadmin=True)
        return self.create_user(first_name, last_name, username, email, password, **extra)

    @transaction.atomic
    def register(self, *, first_name, last_name, email, phone_number, password, referral_code=None):
        """Create an inactive customer account, link the referrer, return the user."""
        user = self.create_user(
            first_name=first_name,
            last_name=last_name,
            username=email,
            email=email,
            password=password,
            phone_number=phone_number,
        )
        if referral_code:
            referrer = UserProfile.objects.filter(code=referral_code).select_related("user").first()
            if referrer:
                user.userprofile.recommended_by = referrer.user
                user.userprofile.save(update_fields=["recommended_by"])
        return user

    def from_uid(self, uidb64):
        try:
            return self.get(pk=urlsafe_base64_decode(uidb64).decode())
        except (TypeError, ValueError, OverflowError, self.model.DoesNotExist):
            return None

    def customers(self):
        return self.filter(is_admin=False).select_related("userprofile")

    def admins(self):
        return self.filter(is_admin=True)


class Account(AbstractBaseUser):
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    username = models.CharField(max_length=50, unique=True)
    email = models.EmailField(max_length=100, unique=True)
    phone_number = models.CharField(max_length=50)

    date_joined = models.DateTimeField(auto_now_add=True)
    is_admin = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=False)
    is_superadmin = models.BooleanField(default=False)
    is_blocked = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username", "first_name", "last_name"]

    objects = AccountManager()

    def __str__(self) -> str:
        return self.email

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def has_perm(self, perm, obj=None):
        return self.is_admin

    def has_module_perms(self, app_label):
        return self.is_admin

    # Lifecycle ---------------------------------------------------------------
    def activate(self):
        self.is_active = True
        self.save(update_fields=["is_active"])

    def block(self):
        self.is_active, self.is_blocked = False, True
        self.save(update_fields=["is_active", "is_blocked"])

    def unblock(self):
        self.is_active, self.is_blocked = True, False
        self.save(update_fields=["is_active", "is_blocked"])

    def wants_email(self, kind: str) -> bool:
        """``kind`` is "order" or "shipping"; defaults to True if there is no profile."""
        profile = getattr(self, "userprofile", None)
        return getattr(profile, f"email_{kind}_updates", True)

    # Tokens & e-mails ---------------------------------------------------------
    def token_link(self, url_name):
        uid = urlsafe_base64_encode(force_bytes(self.pk))
        token = default_token_generator.make_token(self)
        return settings.SITE_URL + reverse(url_name, kwargs={"uidb64": uid, "token": token})

    def check_token(self, token) -> bool:
        return default_token_generator.check_token(self, token)

    def send_activation_email(self):
        send_templated_email(
            "Account Activation",
            "accounts/account_verification_email.html",
            {"user": self, "link": self.token_link("activate")},
            self.email,
        )

    def send_password_reset_email(self):
        send_templated_email(
            "Password Reset",
            "accounts/reset_password_email.html",
            {"user": self, "link": self.token_link("reset_password_validate")},
            self.email,
        )


class UserProfile(models.Model):
    user = models.OneToOneField(Account, on_delete=models.CASCADE)
    address_line_1 = models.CharField(blank=True, max_length=100)
    address_line_2 = models.CharField(blank=True, max_length=100)
    profile_picture = models.ImageField(blank=True, upload_to="profile_pic/")
    city = models.CharField(blank=True, max_length=20)
    state = models.CharField(blank=True, max_length=20)
    country = models.CharField(blank=True, max_length=20)
    pincode = models.CharField(blank=True, max_length=15)
    code = models.CharField(max_length=12, blank=True)
    recommended_by = models.ForeignKey(
        Account, on_delete=models.SET_NULL, blank=True, null=True, related_name="ref_by"
    )
    email_order_updates = models.BooleanField(
        "Order confirmation e-mails", default=True, help_text="Send me an e-mail when I place an order."
    )
    email_shipping_updates = models.BooleanField(
        "Shipping e-mails", default=True, help_text="Send me an e-mail when my order ships."
    )

    def __str__(self) -> str:
        return self.user.full_name

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = generate_ref_code()
        super().save(*args, **kwargs)

    @property
    def full_address(self):
        return f"{self.address_line_1} {self.address_line_2}".strip()

    @property
    def referral_link(self):
        return settings.SITE_URL + reverse("register_with_ref", args=[self.code])
