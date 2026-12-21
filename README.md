# ClinicDesk

An appointment booking app for a small clinic. Built with Django.

## How to run from zero

1. git clone https://github.com/aayu1125/clinicdesk.git
2. cd clinicdesk
3. python -m venv .venv
4. .venv\Scripts\activate  (on Mac/Linux: source .venv/bin/activate)
5. pip install -r requirements.txt
6. Copy .env.example to .env (Windows: Copy-Item .env.example .env, Mac/Linux: cp .env.example .env) and set your own SECRET_KEY in it
7. python manage.py migrate
8. python manage.py runserver
9. Open http://127.0.0.1:8000 in your browser

## Settings (.env)

Settings are read from environment variables, loaded from a .env file. The .env file is private and is never committed.

- SECRET_KEY: Django secret key. Make your own long random value.
- DEBUG: True or False. If the variable is missing, DEBUG is False.
- ALLOWED_HOSTS: comma separated hosts, for example 127.0.0.1,localhost

## Apps

- accounts: users and login
- clinic: doctors, patients and appointments

## Time zone

TIME_ZONE is Asia/Kathmandu. USE_TZ = True makes Django store all dates and times in the database in UTC, one standard time. It converts them to the local time zone only when showing them to users.
## Development

1. pip install -r requirements-dev.txt
2. pre-commit install  (runs Ruff and other checks before every commit)
3. pytest  (uses config.settings.test)
4. ruff check . and ruff format --check .

Settings live in config/settings: base.py (shared), dev.py, prod.py and test.py.
manage.py uses dev, wsgi.py and asgi.py use prod. prod always runs with DEBUG off.
