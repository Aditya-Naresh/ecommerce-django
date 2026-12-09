"""Keep search indexes in sync with catalogue changes.

Changes are collected per transaction and indexed once, after commit, so saving a
product that touches many variations triggers a single re-index.
"""

import threading

from django.db import connection, transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from category.models import Category
from store.models import Brand, Product, Variation

from . import get_backend, get_database_backend

_state = threading.local()


def index_now(product_ids):
    ids = set(product_ids)
    if not ids:
        return
    db = get_database_backend()
    db.index_products(ids)
    backend = get_backend()
    if backend is not db:
        backend.index_products(ids)


def _flush():
    index_now(_state.__dict__.pop("pending", set()))


def schedule(product_ids):
    """Index after the current transaction commits (immediately outside one).

    Every call registers its own on_commit callback, so a rolled-back transaction can
    never leave indexing stuck; the first callback to run flushes the whole batch and
    the rest find nothing to do.
    """
    product_ids = set(product_ids)
    if not product_ids:
        return
    if not connection.in_atomic_block:
        index_now(product_ids)
        return
    _state.__dict__.setdefault("pending", set()).update(product_ids)
    transaction.on_commit(_flush)


@receiver(post_save, sender=Product)
@receiver(post_delete, sender=Product)
def _product_changed(sender, instance, **kwargs):
    if kwargs.get("update_fields") == frozenset({"search_document"}):
        return
    schedule([instance.pk])


@receiver(post_save, sender=Variation)
@receiver(post_delete, sender=Variation)
def _variation_changed(sender, instance, **kwargs):
    schedule([instance.product_id])


@receiver(post_save, sender=Brand)
@receiver(post_save, sender=Category)
def _grouping_changed(sender, instance, created, **kwargs):
    if not created:
        field = "brand" if sender is Brand else "category"
        schedule(Product.objects.filter(**{field: instance}).values_list("pk", flat=True))
