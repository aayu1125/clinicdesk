import contextvars
import re
import uuid

REQUEST_ID_HEADER = "X-Request-ID"

# fullmatch (not "$") so a trailing newline can never slip through.
SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")

# Holds the id of the request being handled. None means "not inside a request".
request_id_var = contextvars.ContextVar("request_id", default=None)


def get_request_id():
    return request_id_var.get() or "-"


class RequestIdMiddleware:
    """Give every request an id: used in log lines and sent back in X-Request-ID."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get(REQUEST_ID_HEADER, "")
        # A client can send anything, so only a safe-looking id is kept.
        request_id = incoming if SAFE_REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            # Always reset, also when the view raised, so the id cannot leak.
            request_id_var.reset(token)
        response[REQUEST_ID_HEADER] = request_id
        return response
