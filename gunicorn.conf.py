"""Gunicorn settings: `gunicorn ecommerce.wsgi` picks this file up automatically."""

import multiprocessing
import os

bind = os.environ.get("GUNICORN_BIND", f"0.0.0.0:{os.environ.get('PORT', '8000')}")
workers = int(os.environ.get("WEB_CONCURRENCY", multiprocessing.cpu_count() * 2 + 1))
threads = int(os.environ.get("GUNICORN_THREADS", 2))
worker_class = "gthread"
timeout = 30
graceful_timeout = 30
keepalive = 5
max_requests = 1000  # recycle workers to bound memory growth
max_requests_jitter = 100
accesslog = "-"
errorlog = "-"
