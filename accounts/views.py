import logging

from django.contrib import auth, messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from activity.models import ActivityLog
from addressbook.models import UserAddressBook
from carts.models import CartItem
from core.utils import safe_next_url
from orders.models import Order

from .forms import (
    ChangePasswordForm,
    DeleteAccountForm,
    NotificationSettingsForm,
    ForgotPasswordForm,
    LoginForm,
    RegistrationForm,
    ResetPasswordForm,
    UserForm,
    UserProfileForm,
)
from .models import Account, UserProfile

logger = logging.getLogger(__name__)

RESET_SESSION_KEY = "reset_password_uid"
REFERRAL_SESSION_KEY = "ref_code"


def register(request, ref_code=None):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if ref_code and UserProfile.objects.filter(code=ref_code).exists():
        request.session[REFERRAL_SESSION_KEY] = ref_code

    form = RegistrationForm(request.POST or None)
    if form.is_valid():
        user = form.register(referral_code=request.session.pop(REFERRAL_SESSION_KEY, None))
        ActivityLog.record(ActivityLog.REGISTER, request=request, user=user)
        try:
            user.send_activation_email()
        except Exception:
            logger.exception("Could not send the activation e-mail to %s", user.email)
            messages.warning(
                request,
                "Your account was created but we could not send the verification e-mail. "
                "Log in with your password to request a new one.",
            )
        else:
            messages.success(request, "We have sent you an e-mail. Please verify your address to log in.")
        return redirect(f"{reverse('login')}?command=verification&email={user.email}")
    return render(request, "accounts/register.html", {"form": form})


@never_cache
def login(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = LoginForm(request, request.POST or None)
    if form.is_valid():
        CartItem.objects.merge_session_into_user(request, form.user)
        auth.login(request, form.user)
        messages.success(request, "You are now logged in.")
        target = request.POST.get("next") or request.GET.get("next")
        return redirect(safe_next_url(request, target, reverse("dashboard")))
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logout(request):
    auth.logout(request)
    messages.success(request, "You are logged out.")
    return redirect("login")


def activate(request, uidb64, token):
    user = Account.objects.from_uid(uidb64)
    if user and user.check_token(token):
        user.activate()
        messages.success(request, "Congratulations! Your account is activated.")
        return redirect("login")
    messages.error(request, "Invalid activation link.")
    return redirect("register")


def forgot_password(request):
    form = ForgotPasswordForm(request.POST or None)
    if form.is_valid():
        form.send_reset_email()
        # Same message whether or not the account exists, to avoid user enumeration.
        messages.success(request, "If an account exists for that address, a reset link has been sent.")
        return redirect("login")
    return render(request, "accounts/forgotPassword.html", {"form": form})


def reset_password_validate(request, uidb64, token):
    user = Account.objects.from_uid(uidb64)
    if user and user.check_token(token):
        request.session[RESET_SESSION_KEY] = user.pk
        messages.success(request, "Please choose a new password.")
        return redirect("resetPassword")
    messages.error(request, "This link has expired.")
    return redirect("login")


def reset_password(request):
    uid = request.session.get(RESET_SESSION_KEY)
    if uid is None:
        messages.error(request, "Please use the link from your e-mail to reset your password.")
        return redirect("forgotPassword")
    user = get_object_or_404(Account, pk=uid)
    form = ResetPasswordForm(user, request.POST or None)
    if form.is_valid():
        form.save()
        ActivityLog.record(ActivityLog.PASSWORD_RESET, request=request, user=user)
        del request.session[RESET_SESSION_KEY]
        messages.success(request, "Password reset successful.")
        return redirect("login")
    return render(request, "accounts/resetPassword.html", {"form": form})


# ----------------------------------------------------------------- Dashboard
@login_required
@never_cache
def dashboard(request):
    context = {
        "orders_count": Order.objects.for_user(request.user).placed().count(),
        "userprofile": UserProfile.objects.get_or_create(user=request.user)[0],
    }
    return render(request, "accounts/dashboard.html", context)


@login_required
def my_orders(request):
    orders = Order.objects.for_user(request.user).placed()
    return render(request, "dashboard/my_orders.html", {"orders": orders})


@login_required
def edit_profile(request):
    userprofile, _ = UserProfile.objects.get_or_create(user=request.user)
    user_form = UserForm(request.POST or None, instance=request.user)
    profile_form = UserProfileForm(request.POST or None, request.FILES or None, instance=userprofile)
    if request.method == "POST" and user_form.is_valid() and profile_form.is_valid():
        user_form.save()
        profile_form.save()
        ActivityLog.record(ActivityLog.PROFILE_UPDATE, request=request)
        messages.success(request, "Your profile has been updated.")
        return redirect("edit_profile")
    context = {"user_form": user_form, "profile_form": profile_form, "userprofile": userprofile}
    return render(request, "dashboard/edit_profile.html", context)


@login_required
def change_password(request):
    form = ChangePasswordForm(request.user, request.POST or None)
    if form.is_valid():
        form.save()
        auth.update_session_auth_hash(request, form.user)
        ActivityLog.record(ActivityLog.PASSWORD_CHANGE, request=request)
        messages.success(request, "Password updated successfully.")
        return redirect("change_password")
    return render(request, "dashboard/change_password.html", {"form": form})


@login_required
def order_detail(request, order_id):
    order = get_object_or_404(Order.objects.for_user(request.user).placed(), pk=order_id)
    return render(request, "dashboard/order_detail.html", {"order": order, "lines": order.lines()})


@login_required
def addressbook(request):
    addresses = UserAddressBook.objects.filter(user=request.user)
    return render(request, "dashboard/addressbook.html", {"addresses": addresses})


@login_required
def account_settings(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    form = NotificationSettingsForm(request.POST or None, instance=profile)
    if form.is_valid():
        form.save()
        ActivityLog.record(ActivityLog.SETTINGS_UPDATE, request=request, message="E-mail preferences")
        messages.success(request, "Your settings have been saved.")
        return redirect("account_settings")
    return render(request, "dashboard/settings.html", {"form": form, "delete_form": DeleteAccountForm(request.user)})


@login_required
@require_POST
def delete_account(request):
    form = DeleteAccountForm(request.user, request.POST)
    if not form.is_valid():
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        context = {"form": NotificationSettingsForm(instance=profile), "delete_form": form}
        return render(request, "dashboard/settings.html", context, status=400)
    user = request.user
    ActivityLog.record(ActivityLog.ACCOUNT_DELETED, request=request, target=user)
    auth.logout(request)
    user.delete()
    messages.success(request, "Your account has been deleted.")
    return redirect("home")


@login_required
def my_activity(request):
    logs = ActivityLog.objects.for_user(request.user)
    page = Paginator(logs, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/activity.html", {"logs": page})
