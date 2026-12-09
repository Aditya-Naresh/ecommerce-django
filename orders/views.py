import json
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import get_template
from django.views.decorators.http import require_POST
from xhtml2pdf import pisa

from activity.models import ActivityLog
from carts.models import CartItem
from carts.views import COUPON_SESSION_KEY, applied_coupon
from core.models import ShopSettings

from . import paypal
from .forms import OrderForm
from .models import Order, Payment


def _pending_order(request, order_number):
    return get_object_or_404(Order, user=request.user, is_ordered=False, order_number=order_number)


@login_required
@require_POST
def place_order(request):
    cart_items = CartItem.objects.for_request(request)
    if not cart_items:
        return redirect("store")
    form = OrderForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please correct the billing details.")
        return redirect("checkout")

    coupon = applied_coupon(request)
    order = Order.create_from_cart(
        user=request.user,
        billing=form.cleaned_data,
        cart_items=cart_items,
        coupon=coupon,
        ip=request.META.get("REMOTE_ADDR", ""),
    )
    context = {"order": order, "cart_items": cart_items, "totals": cart_items.totals(coupon)}
    return render(request, "orders/payments.html", context)


@login_required
@require_POST
def payments(request):
    """Called by the PayPal JS SDK after the buyer approved and captured the payment."""
    try:
        body = json.loads(request.body)
        order = _pending_order(request, body["orderID"])
        capture_id = body["paymentID"]
    except (ValueError, KeyError):
        return HttpResponseBadRequest("Malformed payment payload")

    if paypal.is_configured():
        try:
            paypal.verify_capture(capture_id, order.grand_total)
        except paypal.PayPalError as exc:
            return JsonResponse({"error": str(exc)}, status=402)

    payment = order.pay(
        CartItem.objects.for_request(request),
        method=Payment.PAYPAL,
        status=body.get("status", "COMPLETED"),
        transaction_id=body.get("transID"),
        payment_id=capture_id,
    )
    request.session.pop(COUPON_SESSION_KEY, None)
    ActivityLog.record(ActivityLog.ORDER_PLACED, request=request, target=order, message="PayPal")
    return JsonResponse({"order_number": order.order_number, "transID": payment.transaction_id})


@login_required
@require_POST
def cash_on_delivery(request):
    order = _pending_order(request, request.POST.get("order_number"))
    order.pay(CartItem.objects.for_request(request), method=Payment.CASH_ON_DELIVERY, status="NOT PAID")
    request.session.pop(COUPON_SESSION_KEY, None)
    ActivityLog.record(ActivityLog.ORDER_PLACED, request=request, target=order, message="Cash on delivery")
    return redirect("order_complete_number", order_number=order.order_number)


@login_required
def order_complete(request, order_number=None):
    order_number = order_number or request.GET.get("order_number")
    order = Order.objects.for_user(request.user).placed().filter(order_number=order_number).first()
    if order is None:
        return redirect("home")
    return render(request, "orders/order_complete.html", {"order": order, "lines": order.lines()})


@login_required
@require_POST
def cancel_order(request, order_id):
    order = get_object_or_404(Order.objects.for_user(request.user), pk=order_id)
    order.cancel()
    ActivityLog.record(ActivityLog.ORDER_CANCELLED, request=request, target=order)
    messages.success(request, f"Order {order.order_number} has been cancelled.")
    return redirect("my_orders")


@login_required
def download_invoice(request, order_id):
    orders = Order.objects.placed().select_related("payment", "coupon")
    if not request.user.is_admin:
        orders = orders.for_user(request.user)
    order = get_object_or_404(orders, pk=order_id)

    html = get_template("orders/invoice.html").render({"order": order, "lines": order.lines(), "shop": ShopSettings.load()})
    buffer = BytesIO()
    result = pisa.pisaDocument(BytesIO(html.encode("UTF-8")), buffer, pagesize="letter")
    if result.err:
        return HttpResponse("PDF generation failed", status=500)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="invoice_{order.order_number}.pdf"'
    return response
