"""Shop back-office. Every view requires ``request.user.is_admin``."""

import csv
import json
from datetime import date, timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError
from django.db.models import Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from accounts.models import Account
from activity.models import ActivityLog, client_ip
from core.models import ShopSettings
from category.models import Category
from core.decorators import AdminRequiredMixin, admin_required
from coupon.models import Coupon
from offers.models import CategoryOffer, ProductOffer
from orders import paypal
from orders.models import Order
from store.models import Brand, Color, Images, Product, Size, Variation

from .forms import (
    AdminForm,
    BrandForm,
    CategoryForm,
    CategoryOfferForm,
    ColorForm,
    CouponForm,
    ProductForm,
    ProductOfferForm,
    ShopSettingsForm,
    SizeForm,
    VariationForm,
)


def log(request, action, target=None, message=""):
    ActivityLog.record(action, request=request, target=target, message=message, scope=ActivityLog.ADMIN)


# ------------------------------------------------------------------ Generic bases
class AdminListView(AdminRequiredMixin, ListView):
    """List view whose template receives the *page* under ``context_object_name``."""

    paginate_by = 15
    context_object_name = "data"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context[self.context_object_name] = context["page_obj"]
        return context


class AdminCreateView(AdminRequiredMixin, CreateView):
    def form_valid(self, form):
        response = super().form_valid(form)
        log(self.request, ActivityLog.CREATE, self.object)
        messages.success(self.request, f"{form.instance._meta.verbose_name.capitalize()} saved.")
        return response


class AdminUpdateView(AdminRequiredMixin, UpdateView):
    def form_valid(self, form):
        response = super().form_valid(form)
        log(self.request, ActivityLog.UPDATE, self.object, ", ".join(form.changed_data)[:255])
        messages.success(self.request, f"{form.instance._meta.verbose_name.capitalize()} updated.")
        return response


class AdminDeleteView(AdminRequiredMixin, DeleteView):
    """POST-only delete (confirmation happens in a modal on the list page)."""

    http_method_names = ["post"]

    def form_valid(self, form):
        target = str(self.object)
        try:
            response = super().form_valid(form)
        except IntegrityError:
            messages.error(self.request, "This item is still in use and cannot be deleted.")
            return redirect(self.get_success_url())
        ActivityLog.objects.create(
            actor=self.request.user, actor_email=self.request.user.email, scope=ActivityLog.ADMIN,
            action=ActivityLog.DELETE, target_type=self.model._meta.verbose_name, target_id=str(self.kwargs["pk"]),
            target_repr=target[:200], ip=client_ip(self.request),
        )
        return response


def crud_views(model, form_class, list_url, list_template, form_template, list_name="data", **list_kwargs):
    """Build the (list, create, update, delete) views for a simple model."""
    success = reverse_lazy(list_url)
    queryset = list_kwargs.pop("queryset", model.objects.all())
    return (
        AdminListView.as_view(model=model, queryset=queryset, template_name=list_template,
                              context_object_name=list_name, **list_kwargs),
        AdminCreateView.as_view(model=model, form_class=form_class, template_name=form_template, success_url=success),
        AdminUpdateView.as_view(model=model, form_class=form_class, template_name=form_template, success_url=success),
        AdminDeleteView.as_view(model=model, success_url=success),
    )


# ------------------------------------------------------------------ Dashboard
def decorator(request):
    return render(request, "decorator.html")


def _date_range(request):
    today = date.today()
    start = parse_date(request.GET.get("start_date", "") or "") or today - timedelta(days=30)
    end = parse_date(request.GET.get("end_date", "") or "") or today
    return start, end


@admin_required
def useradmin(request):
    start, end = _date_range(request)
    orders = Order.objects.placed().filter(created_at__date__range=(start, end))
    sales = (
        orders.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(total_revenue=Sum("order_total"))
        .order_by("day")
    )
    sales_json = json.dumps(
        [{"date": s["day"].isoformat(), "total_revenue": s["total_revenue"]} for s in sales], cls=DjangoJSONEncoder
    )
    context = {
        "orders": orders,
        "sales": sales_json,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "revenue": orders.aggregate(t=Sum("order_total"))["t"] or 0,
        "new_orders_count": Order.objects.placed().with_status(Order.NEW).count(),
        "customer_count": Account.objects.customers().count(),
    }
    return render(request, "index.html", context)


@admin_required
def download_sales_report(request):
    start, end = _date_range(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="sales_report_{start}_{end}.csv"'
    writer = csv.writer(response)
    writer.writerow(["Order Number", "Order Total", "Order Date", "User", "Product Name", "Quantity", "Price"])
    orders = (
        Order.objects.placed()
        .filter(created_at__date__range=(start, end))
        .select_related("user")
        .prefetch_related("orderproduct_set__product")
    )
    for order in orders:
        for line in order.orderproduct_set.all():
            writer.writerow([
                order.order_number, order.order_total, f"{order.created_at:%Y-%m-%d %H:%M:%S}",
                order.user, line.product, line.quantity, line.product_price,
            ])
    return response


# ------------------------------------------------------------------ Users
customers = AdminListView.as_view(
    queryset=Account.objects.customers().order_by("id"), template_name="users/customers.html",
    context_object_name="customers", paginate_by=10,
)
admin_list = AdminListView.as_view(
    queryset=Account.objects.admins().order_by("id"), template_name="users/admin_list.html",
    context_object_name="admins", paginate_by=10,
)


@admin_required
@require_POST
def block_user(request, user_id):
    user = get_object_or_404(Account.objects.customers(), pk=user_id)
    user.block()
    log(request, ActivityLog.BLOCK, user)
    return redirect("customers")


@admin_required
@require_POST
def unblock_user(request, user_id):
    user = get_object_or_404(Account.objects.customers(), pk=user_id)
    user.unblock()
    log(request, ActivityLog.UNBLOCK, user)
    return redirect("customers")


@admin_required
@require_POST
def delete_admin(request, user_id):
    if user_id == request.user.pk:
        messages.error(request, "You cannot delete your own account.")
    else:
        admin = get_object_or_404(Account.objects.admins(), pk=user_id)
        log(request, ActivityLog.DELETE, admin, "Admin account")
        admin.delete()
    return redirect("admin_list")


@admin_required
def create_admin(request):
    form = AdminForm(request.POST or None)
    if form.is_valid():
        log(request, ActivityLog.CREATE, form.save(), "Admin account")
        messages.success(request, "Admin created.")
        return redirect("admin_list")
    return render(request, "users/create_admin.html", {"form": form})


# ------------------------------------------------------------------ Catalogue
categories, add_category, edit_category, delete_category = crud_views(
    Category, CategoryForm, "categories", "categories/categories.html", "categories/category_form.html",
    list_name="categories",
)
brands, add_brand, edit_brand, delete_brand = crud_views(
    Brand, BrandForm, "brands", "brands/brands.html", "brands/brand_form.html"
)
products, add_product, edit_product, delete_product = crud_views(
    Product, ProductForm, "products", "products/products.html", "products/product_form.html",
    queryset=Product.objects.select_related("brand", "category").order_by("id"),
)
variations, add_variation, edit_variation, delete_variation = crud_views(
    Variation, VariationForm, "variations", "product_variations/variations.html",
    "product_variations/variation_form.html",
    queryset=Variation.objects.select_related("product", "color", "size").order_by("product__product_name"),
)
_, add_size, _, delete_size = crud_views(Size, SizeForm, "colors_size", "", "variation/size_form.html")
_, add_color, _, delete_color = crud_views(Color, ColorForm, "colors_size", "", "variation/color_form.html")


@admin_required
def colors_size(request):
    context = {"sizes": Size.objects.order_by("name"), "colors": Color.objects.order_by("name")}
    return render(request, "variation/colors&size.html", context)


@admin_required
@require_POST
def delete_image(request, image_id):
    image = get_object_or_404(Images, pk=image_id)
    log(request, ActivityLog.DELETE, image.product, f"Gallery image #{image.pk}")
    image.delete()
    return redirect("edit_product", pk=image.product_id)


# ------------------------------------------------------------------ Offers & coupons
product_offer, add_product_offer, edit_product_offer, delete_product_offer = crud_views(
    ProductOffer, ProductOfferForm, "product_offer", "product_offer/product_offer.html",
    "product_offer/product_offer_form.html", queryset=ProductOffer.objects.order_by("-id"), paginate_by=20,
)
category_offer, add_category_offer, edit_category_offer, delete_category_offer = crud_views(
    CategoryOffer, CategoryOfferForm, "category_offer", "category_offer/category_offer.html",
    "category_offer/category_offer_form.html", queryset=CategoryOffer.objects.order_by("-id"), paginate_by=20,
)
coupons, add_coupon, edit_coupon, delete_coupon = crud_views(
    Coupon, CouponForm, "coupons", "coupons/coupons.html", "coupons/coupon_form.html",
    queryset=Coupon.objects.order_by("-created_at"),
)


# ------------------------------------------------------------------ Orders
_placed = Order.objects.placed().select_related("payment", "user")
orders = AdminListView.as_view(queryset=_placed, template_name="orders/orders.html")
new_orders = AdminListView.as_view(
    queryset=_placed.with_status(Order.NEW), template_name="orders/new_orders.html", paginate_by=20
)
cancelled_orders = AdminListView.as_view(
    queryset=_placed.with_status(Order.CANCELLED), template_name="orders/cancelled_orders.html"
)


@admin_required
def order_detail(request, order_id):
    order = get_object_or_404(Order.objects.select_related("payment", "coupon"), pk=order_id)
    return render(request, "orders/order_detail.html", {"order": order, "products": order.lines()})


@admin_required
@require_POST
def ship(request, order_id):
    order = get_object_or_404(Order, pk=order_id, status=Order.NEW)
    order.ship()
    log(request, ActivityLog.ORDER_SHIPPED, order)
    messages.success(request, "Order marked as shipped and the customer was notified.")
    return redirect("orders")


@admin_required
@require_POST
def deliver(request, order_id):
    order = get_object_or_404(Order, pk=order_id, status=Order.SHIPPED)
    order.status = Order.DELIVERED
    order.save(update_fields=["status", "updated_at"])
    log(request, ActivityLog.ORDER_DELIVERED, order)
    messages.success(request, "Order marked as delivered.")
    return redirect("orders")


@admin_required
@require_POST
def restock(request, order_id):
    order = get_object_or_404(Order, pk=order_id, status=Order.CANCELLED)
    order.restock_items()
    log(request, ActivityLog.RESTOCK, order)
    return redirect("cancelled_orders")


@admin_required
@require_POST
def refund_payment(request, order_id):
    order = get_object_or_404(Order.objects.select_related("payment"), pk=order_id, status=Order.CANCELLED)
    if order.is_refunded or not (order.payment and order.payment.is_paypal):
        messages.error(request, "This order cannot be refunded through PayPal.")
    elif not paypal.is_configured():
        messages.error(request, "PayPal credentials are not configured.")
    else:
        try:
            paypal.refund_capture(order.payment.payment_id, order.grand_total, f"{order.order_number}-refund")
            order.mark_refunded()
            log(request, ActivityLog.REFUND, order, f"${order.grand_total}")
            messages.success(request, "Refund issued.")
        except paypal.PayPalError as exc:
            messages.error(request, str(exc))
    return redirect("cancelled_orders")



# ------------------------------------------------------------------ Shop settings & activity
@admin_required
def shop_settings(request):
    form = ShopSettingsForm(request.POST or None, instance=ShopSettings.load())
    if form.is_valid():
        form.save()
        log(request, ActivityLog.SETTINGS_UPDATE, form.instance, ", ".join(form.changed_data))
        messages.success(request, "Shop settings saved.")
        return redirect("shop_settings")
    return render(request, "settings/shop_settings.html", {"form": form, "object": form.instance})


@admin_required
def activity_log(request):
    logs = ActivityLog.objects.select_related("actor")
    scope = request.GET.get("scope", "")
    action = request.GET.get("action", "")
    q = request.GET.get("q", "").strip()
    start, end = parse_date(request.GET.get("start_date") or ""), parse_date(request.GET.get("end_date") or "")
    if scope:
        logs = logs.filter(scope=scope)
    if action:
        logs = logs.filter(action=action)
    if q:
        from django.db.models import Q

        logs = logs.filter(Q(actor_email__icontains=q) | Q(target_repr__icontains=q) | Q(message__icontains=q))
    if start:
        logs = logs.filter(created_at__date__gte=start)
    if end:
        logs = logs.filter(created_at__date__lte=end)
    query = request.GET.copy()
    query.pop("page", None)
    context = {
        "data": Paginator(logs, 30).get_page(request.GET.get("page")),
        "scopes": ActivityLog.SCOPES,
        "actions": ActivityLog.ACTIONS,
        "querystring": query.urlencode(),
    }
    return render(request, "activity/activity_log.html", context)
