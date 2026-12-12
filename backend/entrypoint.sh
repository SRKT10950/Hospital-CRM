#!/bin/sh
set -e

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "Running database migrations..."
  python manage.py migrate --noinput
fi

if [ "${SEED_ROLES:-true}" = "true" ]; then
  echo "Seeding CRM permissions and standard roles..."
  python manage.py seed_roles
fi

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Starting Django ASGI server on 0.0.0.0:8000..."
exec daphne -b 0.0.0.0 -p 8000 --access-log - config.asgi:application
