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
## Database (PostgreSQL with Docker)

The app uses PostgreSQL 17, started with Docker Compose. Docker Desktop must be running.
The database port is published on `127.0.0.1:5433` only, so it is not reachable from other computers.

Before the first start, copy `.env.example` to `.env`, then set your own `POSTGRES_PASSWORD` and use the same password inside `DATABASE_URL`. `.env` is never committed.

Start the database and wait until it is healthy:

```
docker compose up -d --wait
docker compose ps
```

Create the tables:

```
python manage.py migrate
```

Run the tests (the database must be running; pytest makes its own temporary test database):

```
pytest
```

Health check: `GET /healthz/` returns `200 {"status": "ok"}` when the database answers and `503 {"status": "error"}` when it does not. It needs no login, is never cached, and never shows error details.

Stop the database (your data is kept):

```
docker compose down
```

Stop it and delete all its data (removes the volume):

```
docker compose down -v
```

## Demo data

`python manage.py seed_demo` fills the database with fake departments, doctors, schedules, patients and appointments. It only runs when `DEBUG` is True.

Options: `--doctors 30`, `--patients 10000`, `--days 60` (half in the past, half in the future), `--seed 42`, `--clear` (deletes ALL clinic data and the demo users first), `--batch-size 2000`, `--today YYYY-MM-DD` (fixes "now", so a run is fully repeatable).

All demo users have the password `demo-pass`. Patient record numbers come from a database sequence, which `--clear` restarts at 1.
