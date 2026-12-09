from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector, TrigramWordSimilarity
from django.db import connection
from django.db.models import F, FloatField, Q, Value
from django.db.models.functions import Coalesce, Greatest

CONFIG = "english"
TRIGRAM_THRESHOLD = 0.45  # 0.43 already lets "jacket" match "pocket"


def is_postgres() -> bool:
    return connection.vendor == "postgresql"


class DatabaseBackend:
    name = "database"

    # Querying ---------------------------------------------------------------
    def search(self, queryset, keyword):
        if not is_postgres():
            return queryset.filter(
                Q(product_name__icontains=keyword)
                | Q(description__icontains=keyword)
                | Q(brand__brand_name__icontains=keyword)
                | Q(category__category_name__icontains=keyword)
            ).annotate(search_rank=Value(0.0, output_field=FloatField()))

        query = SearchQuery(keyword, search_type="websearch", config=CONFIG)
        return (
            queryset.annotate(
                text_rank=SearchRank(F("search_document"), query),
                typo_rank=TrigramWordSimilarity(keyword, "product_name"),
            )
            .filter(Q(search_document=query) | Q(typo_rank__gte=TRIGRAM_THRESHOLD))
            .annotate(search_rank=Greatest(Coalesce("text_rank", 0.0), F("typo_rank") * 0.5))
        )

    def suggest(self, prefix, limit=8):
        from store.models import Product

        qs = Product.objects.available().select_related("brand")
        if is_postgres():
            qs = qs.annotate(sim=TrigramWordSimilarity(prefix, "product_name")).filter(
                Q(product_name__istartswith=prefix) | Q(product_name__icontains=prefix) | Q(sim__gte=0.3)
            ).order_by("-sim", "product_name")
        else:
            qs = qs.filter(product_name__icontains=prefix).order_by("product_name")
        return list(qs[:limit])

    # Indexing ---------------------------------------------------------------
    def index_products(self, product_ids):
        if not is_postgres() or not product_ids:
            return
        from store.models import Product

        for p in Product.objects.filter(pk__in=product_ids).select_related("brand", "category"):
            Product.objects.filter(pk=p.pk).update(search_document=self.vector_for(p))

    @staticmethod
    def vector_for(product):
        return (
            SearchVector(Value(product.product_name), weight="A", config=CONFIG)
            + SearchVector(Value(product.brand.brand_name), weight="B", config=CONFIG)
            + SearchVector(Value(product.category.category_name), weight="B", config=CONFIG)
            + SearchVector(Value(product.description or ""), weight="C", config=CONFIG)
        )

    def delete_products(self, product_ids):
        pass  # rows are gone with the product

    def rebuild(self):
        from store.models import Product

        ids = list(Product.objects.values_list("pk", flat=True))
        self.index_products(ids)
        return len(ids)
