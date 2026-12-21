from .base import *

# Fixed fake key: tests must never depend on a real secret.
SECRET_KEY = "test-only-fake-key-not-a-secret"  # noqa: S105
DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
