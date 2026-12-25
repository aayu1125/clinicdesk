# 0003 PostgreSQL in every environment

- Status: Accepted
- Date: 2026-12-25

## Context
SQLite is Django's default, but it behaves differently from PostgreSQL (locking, types, expression indexes).
Bugs that only show up on PostgreSQL would be found in production.

## Decision
PostgreSQL 17 is used in development, tests and CI. The development database runs in Docker Compose (`postgres:17.12`, named volume, healthcheck, port on `127.0.0.1` only, credentials from `.env`).
Django reads one `DATABASE_URL` variable, and CI uses a `postgres:17` service container.

## Consequences
- The same database engine everywhere, so tests catch PostgreSQL problems early (for example the `lower(email)` index).
- Downside: Docker must be running before the project works, and startup is slower than a SQLite file.
- Downside: port clashes happen (a local PostgreSQL held 5432, so we publish 5433), and beginners have more to learn.

## Alternatives considered
- SQLite in dev and tests, PostgreSQL only in production: no setup, but tests do not match production.
- PostgreSQL installed directly on each laptop: no Docker, but versions differ per machine and a reset is awkward.
