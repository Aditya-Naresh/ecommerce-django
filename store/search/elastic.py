import logging

from django.conf import settings
from django.db.models import Case, FloatField, Min, Q, Value, When

from . import get_database_backend

logger = logging.getLogger(__name__)
MAX_HITS = 500

MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "name": {"type": "text", "analyzer": "english", "fields": {"suggest": {"type": "search_as_you_type"}}},
            "description": {"type": "text", "analyzer": "english"},
            "brand": {"type": "text", "fields": {"raw": {"type": "keyword"}}},
            "category": {"type": "text", "fields": {"raw": {"type": "keyword"}}},
            "colors": {"type": "keyword"},
            "sizes": {"type": "keyword"},
            "min_price": {"type": "scaled_float", "scaling_factor": 100},
            "available": {"type": "boolean"},
            "featured": {"type": "boolean"},
            "created": {"type": "date"},
        }
    },
}


class ElasticsearchBackend:
    name = "elasticsearch"

    def __init__(self):
        from elasticsearch import Elasticsearch

        self.index = settings.ELASTICSEARCH_INDEX
        self.client = Elasticsearch(settings.ELASTICSEARCH_URL, request_timeout=5, retry_on_timeout=True)

    # Querying ---------------------------------------------------------------
    def search(self, queryset, keyword):
        try:
            response = self.client.search(
                index=self.index,
                size=MAX_HITS,
                source=False,
                query={
                    "bool": {
                        "must": {
                            "multi_match": {
                                "query": keyword,
                                "fields": ["name^3", "brand^2", "category^2", "description"],
                                "fuzziness": "AUTO:4,8",
                                "prefix_length": 1,
                            }
                        },
                        "filter": {"term": {"available": True}},
                    }
                },
            )
        except Exception:  # cluster down or index missing: degrade gracefully
            logger.exception("Elasticsearch search failed; falling back to database search")
            return get_database_backend().search(queryset, keyword)

        scores = {int(hit["_id"]): hit["_score"] for hit in response["hits"]["hits"]}
        if not scores:
            return queryset.none().annotate(search_rank=Value(0.0, output_field=FloatField()))
        return queryset.filter(pk__in=scores).annotate(
            search_rank=Case(
                *[When(pk=pk, then=Value(score)) for pk, score in scores.items()],
                default=Value(0.0),
                output_field=FloatField(),
            )
        )

    def suggest(self, prefix, limit=8):
        from store.models import Product

        try:
            response = self.client.search(
                index=self.index,
                size=limit,
                source=False,
                query={
                    "bool": {
                        "must": {
                            "multi_match": {
                                "query": prefix,
                                "type": "bool_prefix",
                                "fields": ["name.suggest", "name.suggest._2gram", "name.suggest._3gram"],
                            }
                        },
                        "filter": {"term": {"available": True}},
                    }
                },
            )
        except Exception:
            logger.exception("Elasticsearch suggest failed; falling back to database")
            return get_database_backend().suggest(prefix, limit)
        ids = [int(h["_id"]) for h in response["hits"]["hits"]]
        products = Product.objects.select_related("brand").in_bulk(ids)
        return [products[i] for i in ids if i in products]

    # Indexing ---------------------------------------------------------------
    def ensure_index(self, recreate=False):
        if recreate and self.client.indices.exists(index=self.index):
            self.client.indices.delete(index=self.index)
        if not self.client.indices.exists(index=self.index):
            self.client.indices.create(index=self.index, **MAPPING)

    @staticmethod
    def document(product):
        variations = [v for v in product.variation_set.all() if v.is_active]
        return {
            "name": product.product_name,
            "description": product.description,
            "brand": product.brand.brand_name,
            "category": product.category.category_name,
            "colors": sorted({v.color.name for v in variations if v.color}),
            "sizes": sorted({v.size.name for v in variations if v.size}),
            "min_price": float(product.min_price) if product.min_price is not None else None,
            "available": product.is_available,
            "featured": product.is_featured,
            "created": product.created_date.isoformat(),
        }

    def _products(self, ids=None):
        from store.models import Product

        qs = Product.objects.select_related("brand", "category").prefetch_related(
            "variation_set__color", "variation_set__size"
        ).annotate(min_price=Min("variation__discounted_price", filter=Q(variation__is_active=True)))
        return qs.filter(pk__in=ids) if ids is not None else qs

    def index_products(self, product_ids):
        from elasticsearch.helpers import bulk

        ids = set(product_ids)
        try:
            self.ensure_index()
            found = self._products(ids)
            actions = [
                {"_op_type": "index", "_index": self.index, "_id": p.pk, "_source": self.document(p)} for p in found
            ]
            missing = ids - {p.pk for p in found}
            actions += [{"_op_type": "delete", "_index": self.index, "_id": pk} for pk in missing]
            bulk(self.client, actions, raise_on_error=False)
        except Exception:
            logger.exception("Elasticsearch indexing failed for products %s", sorted(ids)[:20])

    def delete_products(self, product_ids):
        self.index_products(product_ids)  # missing products become deletes

    def rebuild(self):
        from elasticsearch.helpers import bulk

        self.ensure_index(recreate=True)
        count = 0

        def actions():
            nonlocal count
            for p in self._products().iterator(chunk_size=500):
                count += 1
                yield {"_index": self.index, "_id": p.pk, "_source": self.document(p)}

        bulk(self.client, actions(), chunk_size=500)
        self.client.indices.refresh(index=self.index)
        return count
