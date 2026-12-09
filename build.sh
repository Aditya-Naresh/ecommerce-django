#!/usr/bin/env bash
# Render build step: install, collect static files, apply migrations.
# Run with `bash build.sh` (the web editor cannot set the executable bit).
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
