"""Bound inbound request bodies before the gateway buffers or proxies them."""

from udpt_common.request_limits import (
    MAX_API_REQUEST_BYTES,
    MAX_ATTACHMENT_REQUEST_BYTES,
    RequestBodyLimitMiddleware,
)

MAX_UPLOAD_REQUEST_BYTES = MAX_ATTACHMENT_REQUEST_BYTES


class UploadSizeLimitMiddleware(RequestBodyLimitMiddleware):
    """Retain the gateway setting while limiting other API bodies to 1 MiB."""

    def __init__(self, app, max_bytes: int = MAX_UPLOAD_REQUEST_BYTES):
        super().__init__(
            app,
            max_api_bytes=min(max_bytes, MAX_API_REQUEST_BYTES),
            max_upload_bytes=max_bytes,
        )
