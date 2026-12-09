#!/usr/bin/env bash
# Render build step: install, collect static files, apply migrations, optional demo data.
# Run with `bash build.sh` (the web editor cannot set the executable bit).
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input

# Optional demo data (free Render plans have no shell). Set SEED_DEMO=True to load the sample
# catalogue and product photos; it is safe to leave on, existing rows are left alone.
# Logins are only created when DEMO_ADMIN_PASSWORD and DEMO_CUSTOMER_PASSWORD are both set.
if [[ "${SEED_DEMO:-}" == "True" || "${SEED_DEMO:-}" == "true" ]]; then
  seed_args="--images"
  if [[ -z "${DEMO_ADMIN_PASSWORD:-}" || -z "${DEMO_CUSTOMER_PASSWORD:-}" ]]; then
    seed_args="$seed_args --skip-users"
  fi
  python manage.py seed_demo $seed_args
fi
