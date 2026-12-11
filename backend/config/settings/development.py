"""Development settings."""
import os

from .base import *  # noqa: F403, F401

DEBUG = os.environ.get("DEBUG", "true").lower() in ("1", "true", "yes")

if not SECRET_KEY:  # noqa: F405
    SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"

REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = [  # noqa: F405
    "rest_framework.renderers.JSONRenderer",
    "rest_framework.renderers.BrowsableAPIRenderer",
]
