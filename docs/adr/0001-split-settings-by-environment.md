# 0001 Split settings by environment

- Status: Accepted
- Date: 2026-12-25

## Context
One settings file cannot be right for development, tests and production at the same time.
Debug mode, secrets and security options differ, and one wrong value in production is expensive.

## Decision
Settings live in the package `config/settings/`: `base.py` (shared), `dev.py`, `prod.py` and `test.py`.
`manage.py` uses dev, `wsgi.py` and `asgi.py` use prod, and pytest uses test.
Secrets come from the environment (django-environ and a private `.env` file). `SECRET_KEY` is not in `base.py`, and prod has no fallback, so a missing key stops the app.

## Consequences
- Production forces `DEBUG = False`, and test settings can use a fast password hasher.
- Downside: settings are spread over four files, so a new setting must be checked in each one.
- Downside: `from .base import *` hides where a name comes from (Ruff allows it in these files only).

## Alternatives considered
- One `settings.py` with `if` branches on an environment variable: simplest, but the branches pile up and are easy to get wrong.
- Only environment variables, no per-environment files: flexible, but there is nowhere to put code that differs, such as the test password hasher.
- django-configurations: class-based settings, but it adds a dependency and extra magic.
