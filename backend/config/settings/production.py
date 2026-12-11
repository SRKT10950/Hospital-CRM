"""Production settings."""
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403, F401

DEBUG = False

if not SECRET_KEY or SECRET_KEY == "replace-with-a-long-random-secret":  # noqa: F405
    raise ImproperlyConfigured("SECRET_KEY environment variable must be set to a secure value in production.")

if not DATABASE_URL:  # noqa: F405
    raise ImproperlyConfigured("DATABASE_URL environment variable must be set in production.")

SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
X_FRAME_OPTIONS = "DENY"
