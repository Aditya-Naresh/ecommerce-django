from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST

from addressbook.forms import UserAddressForm
from addressbook.models import UserAddressBook
from coupon.forms import CouponForm
from coupon.models import Coupon
from orders.forms import OrderForm
from store.models import Variation
from wishlist.models import Wishlist

from .models import CartItem

COUPON_SESSION_KEY = "coupon_code"


def applied_coupon(request):
    code = request.session.get(COUPON_SESSION_KEY)
    return Coupon.objects.redeemable().filter(code=code).first() if code else None


def _cart_context(request, coupon=None):
    items = CartItem.objects.for_request(request)
    return {"cart_items": items, "totals": items.totals(coupon)}


def cart(request):
    return render(request, "carts/cart.html", _cart_context(request))


@require_POST
def add_cart(request, product_id):
    variation = get_object_or_404(
        Variation.objects.select_related("product"),
        product_id=product_id,
        color_id=request.POST.get("color") or None,
        size_id=request.POST.get("size") or None,
        is_active=True,
    )
    if not variation.in_stock():
        return JsonResponse({"ok": False, "error": "This option is out of stock."}, status=409)
    CartItem.objects.add(request, variation)
    if request.user.is_authenticated:
        Wishlist.objects.filter(user=request.user, product_id=product_id).delete()
    return JsonResponse({"ok": True, "cart_count": CartItem.objects.for_request(request).count()})


def _own_item(request, cart_item_id):
    return get_object_or_404(CartItem.objects.for_request(request), pk=cart_item_id)


@require_POST
def remove_cart(request, cart_item_id):
    _own_item(request, cart_item_id).decrement()
    return redirect("cart")


@require_POST
def remove_cart_item(request, cart_item_id):
    _own_item(request, cart_item_id).delete()
    return redirect("cart")


@require_POST
def update_cart(request):
    item = _own_item(request, request.POST.get("cart_item_id"))
    try:
        item.set_quantity(int(request.POST.get("new_quantity", 1)))
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "Invalid quantity"}, status=400)
    html = render_to_string("carts/_cart_body.html", _cart_context(request), request=request)
    return JsonResponse({"ok": True, "data": html, "cart_count": CartItem.objects.item_count_for(request)})


@login_required
def checkout(request):
    if request.method == "POST":
        coupon_form = CouponForm(request.POST)
        if coupon_form.is_valid():
            request.session[COUPON_SESSION_KEY] = coupon_form.coupon.code
        else:
            for error in coupon_form.errors.get("code", []):
                messages.error(request, error)
        return redirect("checkout")
    if request.GET.get("remove_coupon"):
        request.session.pop(COUPON_SESSION_KEY, None)
        return redirect("checkout")

    coupon = applied_coupon(request)
    context = _cart_context(request, coupon)
    if not context["cart_items"]:
        return redirect("cart")
    if coupon and not context["totals"].discount:
        messages.warning(request, f"Spend more than ${coupon.minimum_amount} to use coupon {coupon.code}.")

    addresses = UserAddressBook.objects.filter(user=request.user)
    default = addresses.filter(status=True).first()
    context.update(
        form=OrderForm(initial=default.as_billing() if default else {"email": request.user.email}),
        addresses=addresses,
        coupon=coupon if context["totals"].discount else None,
        coupon_form=CouponForm(),
    )
    return render(request, "carts/checkout.html", context)
