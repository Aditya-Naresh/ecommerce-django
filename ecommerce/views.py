from django.shortcuts import render

from store.models import Product


def home(request):
    products = Product.objects.available().filter(is_featured=True).with_listing_data().order_by("-created_date")[:12]
    return render(request, "home/home.html", {"products": products})
