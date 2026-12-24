import logging
from unittest.mock import patch

import pytest
from django.db import OperationalError
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_healthz_returns_200_and_ok(client):
    response = client.get(reverse("healthz"))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_returns_503_when_database_fails(client):
    with patch("config.views.connection") as fake_connection:
        fake_connection.cursor.side_effect = OperationalError("boom")
        response = client.get(reverse("healthz"))
    assert response.status_code == 503
    assert response.json() == {"status": "error"}


def test_healthz_never_shows_the_exception_message(client):
    with patch("config.views.connection") as fake_connection:
        fake_connection.cursor.side_effect = OperationalError(
            "connection to db.internal failed, user=admin"
        )
        response = client.get(reverse("healthz"))
    body = response.content.decode()
    assert "db.internal" not in body
    assert "user=admin" not in body
    assert "OperationalError" not in body


def test_healthz_logs_the_exception(client, caplog):
    with patch("config.views.connection") as fake_connection:
        fake_connection.cursor.side_effect = OperationalError("boom")
        with caplog.at_level(logging.ERROR, logger="config.views"):
            client.get(reverse("healthz"))
    assert "Health check failed" in caplog.text
    assert "boom" in caplog.text


def test_healthz_is_not_cached(client):
    response = client.get(reverse("healthz"))
    cache_control = response["Cache-Control"]
    assert "no-store" in cache_control
    assert "no-cache" in cache_control
