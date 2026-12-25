# 0004 pytest with factory_boy

- Status: Accepted
- Date: 2026-12-25

## Context
Django's built-in test classes work, but they need a lot of boilerplate.
Building test users by hand repeats the same lines in every test.

## Decision
Tests use pytest with pytest-django (settings `config.settings.test`) and factory_boy for test data, for example `UserFactory` with unique emails and hashed passwords.
App tests live in `accounts/tests/`, project-wide tests in `tests/`. The option `--strict-markers` catches mistyped markers.

## Consequences
- Short tests with plain `assert`, `parametrize` and ready-made fixtures such as `client` and `caplog`.
- Downside: two more dev dependencies, and `manage.py test` is no longer the way to run tests.
- Downside: factories can hide which data a test depends on, so they should be used with care.

## Alternatives considered
- Django's `TestCase` (unittest): no extra dependency, but more boilerplate and no `parametrize`.
- model_bakery for test data: less code per model, but random fields hide what the test needs.
- JSON fixtures: easy to start, but they break whenever the models change.
