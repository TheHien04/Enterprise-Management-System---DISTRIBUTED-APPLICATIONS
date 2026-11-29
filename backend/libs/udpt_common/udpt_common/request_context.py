"""Safe request correlation identifiers for logs and service-to-service calls."""

from __future__ import annotations

from contextvars import ContextVar, Token
from logging import getLogger
from time import perf_counter
from uuid import UUID, uuid4

REQUEST_ID_HEADER = b"x-request-id"
_request_id: ContextVar[str | None] = ContextVar("udpt_request_id", default=None)
logger = getLogger(__name__)


def get_request_id() -> str | None:
    """Return the validated request identifier for the current async context."""
    return _request_id.get()


def _validated_request_id(headers: list[tuple[bytes, bytes]]) -> str:
    raw_value = next((value for name, value in headers if name.lower() == REQUEST_ID_HEADER), None)
    if raw_value is not None:
        try:
            value = raw_value.decode("ascii")
            parsed = UUID(value)
            if str(parsed) == value.lower():
                return str(parsed)
        except (UnicodeDecodeError, ValueError):
            pass
    return str(uuid4())


class RequestContextMiddleware:
    """Validate or create an RFC 4122 request ID and return it to the caller.

    This pure ASGI middleware avoids buffering request bodies and does not trust
    arbitrary caller-provided strings, preventing log injection through the ID.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _validated_request_id(scope.get("headers", []))
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        token: Token = _request_id.set(request_id)
        started = perf_counter()
        status_code = 500

        async def send_with_request_id(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != REQUEST_ID_HEADER
                ]
                headers.append((REQUEST_ID_HEADER, request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            logger.info(
                "request_completed request_id=%s method=%s path=%s status_code=%d duration_ms=%d",
                request_id,
                scope.get("method", ""),
                scope.get("path", ""),
                status_code,
                round((perf_counter() - started) * 1000),
            )
            _request_id.reset(token)
