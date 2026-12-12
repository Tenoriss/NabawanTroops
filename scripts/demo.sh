#!/bin/sh
# Isolated demo: never target the configured operational database.
set -eu
cd "$(dirname "$0")/.."
export DJANGO_ENV=demo
python manage.py migrate --noinput
python manage.py seed_demo
exec python manage.py runserver "0.0.0.0:${PORT:-8000}" --noreload
