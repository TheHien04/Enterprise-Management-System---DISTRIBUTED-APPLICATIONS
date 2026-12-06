"""ASGI request-body limits shared by the gateway and internal services."""

from __future__ import annotations

from starlette.responses import JSONResponse

MAX_API_REQUEST_BYTES = 1 * 1024 * 1024
MAX_FEDEX_WEBHOOK_REQUEST_BYTES = 2 * 1024 * 1024
MAX_ATTACHMENT_REQUEST_BYTES = 11 * 1024 * 1024


def request_body_limit(
    method: str,
    path: str,
    *,
    max_api_bytes: int,
    max_upload_bytes: int,
    max_webhook_bytes: int = MAX_FEDEX_WEBHOOK_REQUEST_BYTES,
) -> int:
    segments = path.strip("/").split("/")
    is_fedex_aiv_webhook = method.upper() == "POST" and segments == [
        "api",
        "v1",
        "webhooks",
        "fedex",
        "aiv",
    ]
    is_contract_attachment_upload = (
        method.upper() == "POST"
        and len(segments) == 6
        and segments[:3] == ["api", "v1", "contracts"]
        and segments[4:] == ["attachments", "upload"]
    )
    is_shipment_document_upload = method.upper() == "POST" and (
        (
            len(segments) == 6
            and segments[:4] == ["api", "v1", "operations", "shipments"]
            and segments[5] == "documents"
        )
        or (
            len(segments) == 5
            and segments[:3] == ["api", "v1", "shipments"]
            and segments[4] == "documents"
        )
    )
    if is_fedex_aiv_webhook:
        return max_webhook_bytes
    return (
        max_upload_bytes
        if is_contract_attachment_upload or is_shipment_document_upload
        else max_api_bytes
    )


class RequestBodyLimitMiddleware:
    """Cap request bodies before application middleware or handlers buffer them."""

    def __init__(
        self,
        app,
        *,
        max_api_bytes: int = MAX_API_REQUEST_BYTES,
        max_webhook_bytes: int = MAX_FEDEX_WEBHOOK_REQUEST_BYTES,
        max_upload_bytes: int = MAX_ATTACHMENT_REQUEST_BYTES,
    ):
        if max_api_bytes < 0 or max_webhook_bytes < 0 or max_upload_bytes < max_api_bytes:
            raise ValueError(
                "Request body limits must be non-negative and upload limit >= API limit"
            )
        self.app = app
        self.max_api_bytes = max_api_bytes
        self.max_webhook_bytes = max_webhook_bytes
        self.max_upload_bytes = max_upload_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = request_body_limit(
            scope.get("method", "GET"),
            scope.get("path", "/"),
            max_api_bytes=self.max_api_bytes,
            max_upload_bytes=self.max_upload_bytes,
            max_webhook_bytes=self.max_webhook_bytes,
        )
        content_lengths = [
            value for name, value in scope.get("headers", []) if name.lower() == b"content-length"
        ]
        if content_lengths:
            try:
                if len(content_lengths) != 1 or int(content_lengths[0]) < 0:
                    raise ValueError
                if int(content_lengths[0]) > limit:
                    await self._reject(scope, receive, send, limit)
                    return
            except ValueError:
                await self._bad_request(scope, receive, send)
                return

        messages = []
        body_size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = message.get("body", b"")
            if len(chunk) > limit - body_size:
                await self._reject(scope, receive, send, limit)
                return
            body_size += len(chunk)
            messages.append(message)
            if not message.get("more_body", False):
                break

        index = 0

        async def replay_receive():
            nonlocal index
            if index < len(messages):
                message = messages[index]
                index += 1
                return message
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)

    async def _reject(self, scope, receive, send, limit: int) -> None:
        response = JSONResponse(
            status_code=413,
            content={
                "success": False,
                "error": {
                    "code": "PAYLOAD_TOO_LARGE",
                    "message": f"Request body exceeds the {limit // (1024 * 1024)} MiB limit",
                },
            },
        )
        await response(scope, receive, send)

    async def _bad_request(self, scope, receive, send) -> None:
        response = JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": {
                    "code": "INVALID_CONTENT_LENGTH",
                    "message": "Invalid Content-Length header",
                },
            },
        )
        await response(scope, receive, send)
