from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def admin_required(view):
    """Allow only logged-in shop admins; others go to the 'unauthorized' page."""

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin:
            return redirect("decorator")
        return view(request, *args, **kwargs)

    return wrapper


class AdminRequiredMixin:
    """Class-based-view counterpart of :func:`admin_required`."""

    @classmethod
    def as_view(cls, **initkwargs):
        return admin_required(super().as_view(**initkwargs))
