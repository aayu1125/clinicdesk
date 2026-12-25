from .base import *

SECRET_KEY = env("SECRET_KEY")

# Production never runs with debug on, whatever the environment says.
DEBUG = False

# These settings are only right when the site is served over HTTPS.
# Send every plain HTTP request to HTTPS.
SECURE_SSL_REDIRECT = True
# Send the session and CSRF cookies over HTTPS only.
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# Tell browsers to use HTTPS only. One hour to start; raise it once HTTPS works.
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# Production logs are JSON, one object per line.
LOGGING["handlers"]["console"]["formatter"] = "json"
