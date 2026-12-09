from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .models import ActivityLog, client_ip


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    ActivityLog.record(ActivityLog.LOGIN, request=request, user=user)


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if user is not None:
        ActivityLog.record(ActivityLog.LOGOUT, request=request, user=user)


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs):
    ActivityLog.objects.create(
        scope=ActivityLog.CUSTOMER, action=ActivityLog.LOGIN_FAILED,
        actor_email=(credentials.get("email") or credentials.get("username") or "")[:100],
        ip=client_ip(request),
    )
