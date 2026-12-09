from django.core.management.base import BaseCommand

from store.search import get_backend, get_database_backend


class Command(BaseCommand):
    help = "Rebuild the product search index (Postgres search documents and, if enabled, Elasticsearch)."

    def handle(self, *args, **options):
        n = get_database_backend().rebuild()
        self.stdout.write(f"Database search documents: {n} products")
        backend = get_backend()
        if backend.name != "database":
            n = backend.rebuild()
            self.stdout.write(f"{backend.name}: indexed {n} products")
        self.stdout.write(self.style.SUCCESS("Search index rebuilt."))
