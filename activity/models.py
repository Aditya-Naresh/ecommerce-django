from django.conf import settings
from django.db import models


class ActivityLogQuerySet(models.QuerySet):
    def admin(self):
        return self.filter(scope=ActivityLog.ADMIN)

    def customer(self):
        return self.filter(scope=ActivityLog.CUSTOMER)

    def for_user(self, user):
        return self.filter(actor=user)


class ActivityLog(models.Model):
    ADMIN, CUSTOMER = "admin", "customer"
    SCOPES = [(ADMIN, "Admin"), (CUSTOMER, "Customer")]

    # Actions -------------------------------------------------------------
    CREATE, UPDATE, DELETE = "create", "update", "delete"
    LOGIN, LOGOUT, LOGIN_FAILED, REGISTER = "login", "logout", "login_failed", "register"
    PASSWORD_CHANGE, PASSWORD_RESET, PROFILE_UPDATE, SETTINGS_UPDATE = (
        "password_change", "password_reset", "profile_update", "settings_update"
    )
    ORDER_PLACED, ORDER_CANCELLED, ORDER_SHIPPED, ORDER_DELIVERED = (
        "order_placed", "order_cancelled", "order_shipped", "order_delivered"
    )
    RESTOCK, REFUND, BLOCK, UNBLOCK, ACCOUNT_DELETED = "restock", "refund", "block", "unblock", "account_deleted"
    ACTIONS = [
        (CREATE, "Created"), (UPDATE, "Updated"), (DELETE, "Deleted"),
        (LOGIN, "Logged in"), (LOGOUT, "Logged out"), (LOGIN_FAILED, "Failed login"), (REGISTER, "Registered"),
        (PASSWORD_CHANGE, "Changed password"), (PASSWORD_RESET, "Reset password"),
        (PROFILE_UPDATE, "Updated profile"), (SETTINGS_UPDATE, "Updated settings"),
        (ORDER_PLACED, "Placed order"), (ORDER_CANCELLED, "Cancelled order"),
        (ORDER_SHIPPED, "Shipped order"), (ORDER_DELIVERED, "Delivered order"),
        (RESTOCK, "Restocked"), (REFUND, "Refunded"), (BLOCK, "Blocked user"), (UNBLOCK, "Unblocked user"),
        (ACCOUNT_DELETED, "Deleted account"),
    ]

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="activity"
    )
    actor_email = models.CharField(max_length=100, blank=True, help_text="Kept if the user is deleted")
    scope = models.CharField(max_length=10, choices=SCOPES, db_index=True)
    action = models.CharField(max_length=20, choices=ACTIONS, db_index=True)
    target_type = models.CharField(max_length=50, blank=True)
    target_id = models.CharField(max_length=50, blank=True)
    target_repr = models.CharField(max_length=200, blank=True)
    message = models.CharField(max_length=255, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = ActivityLogQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.actor_email or 'system'} {self.get_action_display()} {self.target_repr}".strip()

    @classmethod
    def record(cls, action, *, request=None, user=None, target=None, message="", scope=None):
        """Write one log entry. ``user`` defaults to ``request.user``; scope to admin/customer by the actor."""
        if user is None and request is not None and request.user.is_authenticated:
            user = request.user
        if scope is None:
            scope = cls.ADMIN if getattr(user, "is_admin", False) else cls.CUSTOMER
        return cls.objects.create(
            actor=user if user is not None and user.pk else None,
            actor_email=getattr(user, "email", "") or "",
            scope=scope,
            action=action,
            target_type=target._meta.verbose_name if target is not None else "",
            target_id=str(target.pk) if target is not None and target.pk else "",
            target_repr=str(target)[:200] if target is not None else "",
            message=message[:255],
            ip=client_ip(request),
        )


def client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")
    return ip or None
