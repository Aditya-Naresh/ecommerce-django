from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from category.models import Category
from store.models import Brand

from .context_processors import MENU_CACHE_KEY


@receiver([post_save, post_delete], sender=Category)
@receiver([post_save, post_delete], sender=Brand)
def invalidate_menus(**kwargs):
    cache.delete(MENU_CACHE_KEY)
