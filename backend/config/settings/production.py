"""Production settings for Coolify and local-network deployments."""
import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403, F401

DEBUG = False

if not SECRET_KEY or SECRET_KEY == "replace-with-a-long-random-secret":  # noqa: F405
    raise ImproperlyConfigured("SECRET_KEY environment variable must be set to a secure value in production.")

if not HAS_CONFIGURED_DB:  # noqa: F405
    raise ImproperlyConfigured(
        "Configure an existing database via DATABASE_URL or DB_HOST, DB_NAME, DB_USER, and DB_PASSWORD."
    )

# Serve static assets via WhiteNoise (Django admin / DRF static)
if "whitenoise.middleware.WhiteNoiseMiddleware" not in MIDDLEWARE:  # noqa: F405
    _sec_idx = MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1  # noqa: F405
    MIDDLEWARE.insert(_sec_idx, "whitenoise.middleware.WhiteNoiseMiddleware")  # noqa: F405

# Respect reverse-proxy headers (Coolify / Traefik / Nginx)
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Cookie security: default false for plain HTTP local-network access;
# set SESSION_COOKIE_SECURE=true and CSRF_COOKIE_SECURE=true when serving over HTTPS.
SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
CSRF_COOKIE_SECURE = os.environ.get("CSRF_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")

SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
