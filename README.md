# GreatKart — Django e-commerce

A Django 6 storefront with a custom admin back-office: catalogue with colour/size
variations, product and category offers, coupons, cart, checkout (PayPal or cash
on delivery), PDF invoices, wishlist, address book, reviews and referral links.

## Run it locally

Requires Python 3.12+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env           # then set SECRET_KEY to any long random string
python manage.py migrate
python manage.py seed_demo     # demo catalogue + logins (optional)
python manage.py runserver
```

Open http://127.0.0.1:8000.

| Login | Password | Where |
|---|---|---|
| `admin@example.com` | `admin12345` | shop admin at `/admin/`, Django admin at `/dj-admin/` |
| `customer@example.com` | `customer12345` | storefront |

Coupon `WELCOME50` takes $50 off orders over $500.

With the default `.env`:

* the database is SQLite (`db.sqlite3`); set `DATABASE_URL` for Postgres;
* e-mails (activation, password reset, order confirmation) are **printed to the
  terminal** running `runserver`; set `EMAIL_HOST` etc. for SMTP;
* uploaded images are saved in a temporary directory (`<tmp>/greatkart-media`,
  override with `MEDIA_ROOT`) and served by `runserver`; they disappear when the
  OS clears its temp folder. Set the `CLOUDINARY_*` variables when hosting;
* without `PAYPAL_CLIENT_ID` the PayPal button is hidden; Cash on Delivery works.

To try reviews: place an order, then in `/admin/` → Orders mark it *Shipped* and
then *Delivered*; the customer can now review the product.

## Settings and activity logs

* **Customers:** *Dashboard → Settings* to choose which order and shipping e-mails they get, or to delete
  their account (asks for the password; past orders are kept, unlinked). *Dashboard → Activity* lists
  their logins, orders, profile and password changes.
* **Admins:** `/admin/settings/` edits store name, contact details (shown in the footer and on invoices),
  tax rate and coupon minimum. `/admin/activity/` is a filterable log of every admin action and
  customer event, including failed logins.

## Search

`SEARCH_BACKEND` picks the product search engine; the storefront search, filters and the
search-as-you-type box work the same with either.

* `database` (default): Postgres full-text search (weighted name > brand/category > description,
  GIN-indexed, ranked "Best match") plus trigram matching for typos such as "pufer". SQLite falls
  back to a simple substring search.
* `elasticsearch`: Elasticsearch 9 with fuzzy matching (also handles swapped letters like "jaket")
  and `search_as_you_type` suggestions. If the cluster is unreachable, search falls back to the
  database backend and logs an error, so the shop keeps working.

Indexes are updated automatically after each commit when products, variations, brands or
categories change. Rebuild everything with `python manage.py search_index`.

## Running with Postgres, Redis and Elasticsearch

```bash
docker compose up -d     # change host ports with POSTGRES_PORT, REDIS_PORT, ELASTICSEARCH_PORT
```

Add to `.env` (adjust ports if you changed them):

```
DATABASE_URL=postgres://greatkart:greatkart@localhost:5432/greatkart
REDIS_URL=redis://localhost:6379/0
SEARCH_BACKEND=elasticsearch
ELASTICSEARCH_URL=http://localhost:9200
```

then `python manage.py migrate && python manage.py seed_demo && python manage.py search_index`.

## Scaling notes

* **Redis** (`REDIS_URL`) holds the cache (menus, shop settings) and sessions (`cached_db`),
  shared by every worker and server. Without it a per-process memory cache is used.
* **Database connections**: each worker keeps a psycopg 3 pool (`DB_POOL_MAX_SIZE`, default 10).
  With many workers or servers, put PgBouncer in front of Postgres and size the pools so
  `workers × servers × DB_POOL_MAX_SIZE` stays under Postgres' `max_connections`.
* **Gunicorn**: `gunicorn ecommerce.wsgi` reads `gunicorn.conf.py` (threaded workers,
  `WEB_CONCURRENCY` default 2 × CPUs + 1, workers recycled every ~1000 requests).
* **Images** are served from Cloudinary's CDN in production.

## Tests

```bash
python manage.py test
```

## Project layout

| App | Responsibility |
|---|---|
| `core` | `ShopSettings` (store name, contact, tax rate, coupon minimum), shared context processor, template tags, form/auth helpers, `seed_demo` |
| `accounts` | custom user, registration/activation, profile, referral links |
| `store` / `category` | catalogue, variations, reviews, filtering; `store/search/` holds the search backends |
| `offers` / `coupon` | product & category offers, coupons |
| `carts` | session/user cart and price totals |
| `orders` | order creation, payment, stock, invoices, PayPal client |
| `addressbook` / `wishlist` | saved addresses, wishlist |
| `activity` | audit log of admin actions and customer account events (with IP) |
| `useradmin` | shop back-office (admins only) |

Business rules live on models, managers and forms; views only handle HTTP.

## Deployment

### Render (free plan)

1. Create a **Web Service** from this repo (or use `render.yaml` as a Blueprint) with
   build command `bash build.sh` and start command `gunicorn ecommerce.wsgi`. Render's default
   start command (`gunicorn app:app`) does not work for this project.
2. Set the environment variables listed in `render.yaml`: `DATABASE_URL` (Postgres),
   `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` / `SITE_URL` (your `https://...onrender.com`
   address), the three `CLOUDINARY_*` values, SMTP and PayPal credentials.
3. Uploaded images are stored in Cloudinary. `REQUIRE_CLOUDINARY=True` makes the app refuse
   to start without Cloudinary credentials, because Render's disk is wiped on every deploy.
4. Free instances sleep after 15 minutes without traffic; the first request then takes ~50 s.

### Any other host

Set `DEBUG=False`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`,
`SITE_URL`, `DATABASE_URL`, Cloudinary, SMTP and PayPal variables (see
`.env.example`), then `python manage.py collectstatic` and run
`gunicorn ecommerce.wsgi`. Static files are served by WhiteNoise. Set `REDIS_URL`, and
`SEARCH_BACKEND`/`ELASTICSEARCH_URL` if you use Elasticsearch; run
`python manage.py search_index` once after the first deploy.
