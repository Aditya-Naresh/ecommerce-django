from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.utils import safe_next_url

from .forms import UserAddressForm
from .models import UserAddressBook


def _back(request):
    return safe_next_url(request, request.POST.get("next") or request.GET.get("next"), "addressbook")


@login_required
@require_POST
def make_default(request, address_id):
    get_object_or_404(UserAddressBook, pk=address_id, user=request.user).make_default()
    return redirect(_back(request))


@login_required
def address_form(request, address_id=None):
    address = get_object_or_404(UserAddressBook, pk=address_id, user=request.user) if address_id else None
    form = UserAddressForm(request.POST or None, instance=address)
    if form.is_valid():
        saved = form.save(commit=False)
        saved.user = request.user
        saved.save()
        if not UserAddressBook.objects.filter(user=request.user, status=True).exists():
            saved.make_default()
        messages.success(request, "Address saved.")
        return redirect(_back(request))
    context = {"form": form, "address": address, "next": request.GET.get("next", "")}
    return render(request, "addressbook/addressform.html", context)


@login_required
@require_POST
def delete_address(request, address_id):
    get_object_or_404(UserAddressBook, pk=address_id, user=request.user).delete()
    messages.success(request, "Address deleted.")
    return redirect(_back(request))
