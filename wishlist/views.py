from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.utils import safe_next_url
from store.models import Product

from .models import Wishlist


@login_required
def my_wishlist(request):
    items = Wishlist.objects.filter(user=request.user).select_related("product__brand", "product__category")
    product_ids = [item.product_id for item in items]
    products = Product.objects.filter(pk__in=product_ids).with_listing_data()
    return render(request, "wishlist/wishlist.html", {"products": products})


@login_required
@require_POST
def toggle_wishlist(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    item, created = Wishlist.objects.get_or_create(user=request.user, product=product)
    if created:
        messages.success(request, f"{product} added to your wishlist.")
    else:
        item.delete()
        messages.info(request, f"{product} removed from your wishlist.")
    return redirect(safe_next_url(request, request.POST.get("next"), "my_wishlist"))
