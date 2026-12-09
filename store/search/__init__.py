"""Pluggable product search.

``SEARCH_BACKEND = "database"`` (default) uses Postgres full-text search with trigram
typo tolerance, or a simple ``icontains`` search on other databases.
``SEARCH_BACKEND = "elasticsearch"`` uses Elasticsearch/OpenSearch and falls back to the
database backend if the cluster is unreachable.
"""

from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=None)
def _backend(name):
    if name == "elasticsearch":
        from .elastic import ElasticsearchBackend

        return ElasticsearchBackend()
    from .database import DatabaseBackend

    return DatabaseBackend()


def get_backend():
    return _backend(settings.SEARCH_BACKEND)


def get_database_backend():
    return _backend("database")
