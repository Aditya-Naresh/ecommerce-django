from django.core.cache import cache

from carts.models import Cart
from category.models import Category
from core.models import ShopSettings
from store.models import Brand

MENU_CACHE_KEY = "storefront_menus"


def menus():
    """Category/brand menus, cached; invalidated by core.signals on change."""
    data = cache.get(MENU_CACHE_KEY)
    if data is None:
        data = {"categories": list(Category.objects.all()), "brands": list(Brand.objects.all())}
        cache.set(MENU_CACHE_KEY, data, 3600)
    return data


def storefront(request):
    """Data shared by every storefront page (navbar menus, cart badge, PayPal)."""
    from django.conf import settings

    shop = ShopSettings.load()
    if request.path.startswith(("/admin/", "/dj-admin/")):
        return {"shop": shop}
    m = menus()
    return {
        "shop": shop,
        "menu_categories": m["categories"],
        "menu_brands": m["brands"],
        "cart_count": Cart.objects.item_count_for(request),
        "PAYPAL_CLIENT_ID": settings.PAYPAL_CLIENT_ID,
    }
