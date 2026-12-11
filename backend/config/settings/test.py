"""Test settings."""
import os

from .base import *  # noqa: F403, F401

DEBUG = False
if not SECRET_KEY:  # noqa: F405
    SECRET_KEY = "test-only-insecure-key"

# Use faster password hasher in tests
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# Allow SQLite for fast local test runs when PostgreSQL test DB is not configured
if os.environ.get("TEST_USE_SQLITE", "true").lower() in ("1", "true", "yes"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }
