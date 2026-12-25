import json
import logging
import re

import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from config.logging_utils import JsonFormatter, RequestIdFilter
from config.middleware import REQUEST_ID_HEADER, RequestIdMiddleware, request_id_var

GOOD_ID = "abcdef12-3456-7890"
NEW_ID = re.compile(r"[0-9a-f]{32}")


def make_middleware(view=None):
    def default_view(request):
        return HttpResponse("ok")

    return RequestIdMiddleware(view or default_view)


def get_with_id(middleware, incoming=None):
    headers = {} if incoming is None else {REQUEST_ID_HEADER: incoming}
    return middleware(RequestFactory().get("/", headers=headers))


def test_valid_incoming_id_is_kept():
    response = get_with_id(make_middleware(), GOOD_ID)
    assert response[REQUEST_ID_HEADER] == GOOD_ID


@pytest.mark.parametrize(
    "bad_id",
    [
        "short",
        "x" * 65,
        "has spaces in it 123",
        "semi;colon-12345",
        "id-\u00e9\u00e9-12345678",
        "abcdefgh12\n",
        "",
    ],
)
def test_unsafe_incoming_id_is_replaced(bad_id):
    response = get_with_id(make_middleware(), bad_id)
    new_id = response[REQUEST_ID_HEADER]
    assert new_id != bad_id
    assert NEW_ID.fullmatch(new_id)


def test_response_always_has_an_id():
    response = get_with_id(make_middleware())
    assert NEW_ID.fullmatch(response[REQUEST_ID_HEADER])


def test_two_requests_get_different_ids():
    middleware = make_middleware()
    first = get_with_id(middleware)[REQUEST_ID_HEADER]
    second = get_with_id(middleware)[REQUEST_ID_HEADER]
    assert first != second


def test_id_is_available_inside_the_view():
    seen = {}

    def view(request):
        seen["id"] = request_id_var.get()
        return HttpResponse("ok")

    get_with_id(make_middleware(view), GOOD_ID)
    assert seen["id"] == GOOD_ID


def test_request_id_is_in_log_records(caplog):
    # caplog has its own handler, so give it the same filter the real handler has.
    caplog.handler.addFilter(RequestIdFilter())
    logger = logging.getLogger("tests.request_id")

    def view(request):
        logger.warning("inside the request")
        return HttpResponse("ok")

    with caplog.at_level(logging.WARNING, logger="tests.request_id"):
        response = get_with_id(make_middleware(view), GOOD_ID)

    record = next(r for r in caplog.records if r.name == "tests.request_id")
    assert record.request_id == GOOD_ID
    assert response[REQUEST_ID_HEADER] == GOOD_ID


def test_id_is_cleared_after_a_request():
    get_with_id(make_middleware(), GOOD_ID)
    assert request_id_var.get() is None


def test_id_is_cleared_after_an_exception():
    def broken_view(request):
        raise ValueError("boom")

    with pytest.raises(ValueError):
        get_with_id(make_middleware(broken_view), GOOD_ID)
    assert request_id_var.get() is None


def test_json_formatter_writes_one_json_object():
    record = logging.LogRecord("app", logging.INFO, __file__, 1, "hello %s", ("world",), None)
    RequestIdFilter().filter(record)
    data = json.loads(JsonFormatter().format(record))
    assert data["message"] == "hello world"
    assert data["level"] == "INFO"
    assert data["request_id"] == "-"
    assert {"time", "logger"} <= data.keys()


@pytest.mark.django_db
def test_middleware_is_wired_into_the_site(client):
    response = client.get("/healthz/")
    assert NEW_ID.fullmatch(response[REQUEST_ID_HEADER])
    response = client.get("/healthz/", headers={REQUEST_ID_HEADER: GOOD_ID})
    assert response[REQUEST_ID_HEADER] == GOOD_ID
