from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Max, Min
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from category.models import Category

from .forms import ReviewForm
from .models import Brand, Color, Product, Size, Variation


def _filter_options():
    variations = Variation.objects.filter(is_active=True, product__is_available=True)
    return {
        "filter_categories": Category.objects.filter(product__is_available=True).distinct(),
        "filter_brands": Brand.objects.filter(product__is_available=True).distinct(),
        "filter_colors": Color.objects.filter(variation__in=variations).distinct(),
        "filter_sizes": Size.objects.filter(variation__in=variations).distinct().order_by("id"),
        "price_range": variations.aggregate(min=Min("discounted_price"), max=Max("discounted_price")),
        "sort_options": [
            ("newest", "Newest"),
            ("price", "Price: Low to High"),
            ("-price", "Price: High to Low"),
            ("name", "Name"),
        ],
    }


def _int_list(request, key):
    return [v for v in request.GET.getlist(key) if v.isdigit()]


def store(request, category_slug=None, brand_slug=None):
    """Product listing: all products, a category, a brand, or a search; with filters."""
    products = Product.objects.available()
    heading = "Our Store"
    if category_slug:
        category = get_object_or_404(Category, slug=category_slug)
        products, heading = products.filter(category=category), category.category_name
    elif brand_slug:
        brand = get_object_or_404(Brand, slug=brand_slug)
        products, heading = products.filter(brand=brand), brand.brand_name

    keyword = request.GET.get("keyword", "").strip()
    if keyword:
        products, heading = products.search(keyword), f'Results for "{keyword}"'

    selected = {
        "category": _int_list(request, "category"),
        "brand": _int_list(request, "brand"),
        "color": _int_list(request, "color"),
        "size": _int_list(request, "size"),
    }
    products = (
        products.filtered(
            categories=selected["category"],
            brands=selected["brand"],
            colors=selected["color"],
            sizes=selected["size"],
            min_price=request.GET.get("min_price") or None,
            max_price=request.GET.get("max_price") or None,
        )
        .with_listing_data()
        .sorted_by(request.GET.get("sort"), relevance=bool(keyword))
    )

    page = Paginator(products, settings.STORE_PAGE_SIZE).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    context = {
        "products": page,
        "product_count": page.paginator.count,
        "heading": heading,
        "keyword": keyword,
        "selected": selected,
        "sort_options": ([("relevance", "Best match")] if keyword else []) + _filter_options()["sort_options"],
        "querystring": query.urlencode(),
        **{k: v for k, v in _filter_options().items() if k != "sort_options"},
    }
    template = "store/_product_grid.html" if request.headers.get("x-requested-with") == "fetch" else "store/store.html"
    return render(request, template, context)


def search(request):
    return store(request)


def suggest(request):
    """Search-as-you-type: up to 8 product names for the navbar box."""
    from .search import get_backend

    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})
    results = [
        {"name": p.product_name, "brand": p.brand.brand_name, "url": p.get_url()}
        for p in get_backend().suggest(q[:100])
    ]
    return JsonResponse({"results": results})


def product_detail(request, brand_slug, product_slug):
    product = get_object_or_404(
        Product.objects.available().with_listing_data(), brand__slug=brand_slug, slug=product_slug
    )
    variations = list(product.active_variations().order_by("color__name", "size_id"))
    colors = {v.color_id: v for v in variations if v.color_id}.values()
    context = {
        "product": product,
        "variation_data": product.variation_data(variations),
        "colors": colors,
        "gallery": product.images_set.all(),
        "reviews": product.approved_reviews(),
        "can_review": product.can_be_reviewed_by(request.user),
    }
    return render(request, "store/product_detail.html", context)


@login_required
@require_POST
def submit_review(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    if not product.can_be_reviewed_by(request.user):
        messages.error(request, "You can only review products that were delivered to you.")
        return redirect(product.get_url())
    form = ReviewForm.for_user(request.POST, product, request.user)
    if form.is_valid():
        updating = form.instance.pk is not None
        review = form.save(commit=False)
        review.ip = request.META.get("REMOTE_ADDR", "")
        review.save()
        messages.success(request, "Thank you! Your review has been " + ("updated." if updating else "submitted."))
    else:
        messages.error(request, "Please choose a rating before submitting your review.")
    return redirect(product.get_url() + "#reviews")


def brand_list(request):
    return render(request, "store/brand_list.html", {"brands": Brand.objects.all()})


def category_list(request):
    return render(request, "store/category_list.html", {"categories": Category.objects.all()})
