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

if [ -n "${ADMIN_USERNAME:-}" ] && [ -n "${ADMIN_PASSWORD:-}" ]; then
  echo "Ensuring initial admin account exists..."
  python -c "
import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.production')
django.setup()
from apps.accounts.models import Role, User, UserRole
username = os.environ['ADMIN_USERNAME'].strip()
password = os.environ['ADMIN_PASSWORD']
email = os.environ.get('ADMIN_EMAIL', '').strip() or None
full_name = os.environ.get('ADMIN_FULL_NAME', 'System Admin').strip()
user, created = User.objects.get_or_create(
    username=username,
    defaults={'email': email, 'full_name': full_name, 'is_staff': True, 'is_superuser': True, 'is_active': True},
)
if created:
    user.set_password(password)
    user.save(update_fields=['password'])
    print(f'Created initial admin user: {username}')
else:
    print(f'Admin user already exists: {username} (unchanged)')
role = Role.objects.filter(code='system_admin', is_active=True).first()
if role is not None:
    UserRole.objects.get_or_create(user=user, role=role, defaults={'is_active': True})
"
fi

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Starting Django ASGI server on 0.0.0.0:8000..."
exec daphne -b 0.0.0.0 -p 8000 --access-log - config.asgi:application
