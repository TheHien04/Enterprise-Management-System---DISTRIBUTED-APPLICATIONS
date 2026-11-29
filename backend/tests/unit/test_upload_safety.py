import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from udpt_common.exceptions import AppError, ValidationError
from udpt_common.request_limits import RequestBodyLimitMiddleware
from udpt_common.service_auth import install_service_auth

from backend.gateway.app.middleware import UploadSizeLimitMiddleware

ROOT = Path(__file__).resolve().parents[3]
UPLOADS_PATH = ROOT / "backend/services/contract-service/app/core/uploads.py"
spec = importlib.util.spec_from_file_location("contract_uploads", UPLOADS_PATH)
uploads = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = uploads
spec.loader.exec_module(uploads)
MAX_ATTACHMENT_BYTES = uploads.MAX_ATTACHMENT_BYTES
safe_pdf_filename = uploads.safe_pdf_filename
validate_pdf_upload = uploads.validate_pdf_upload


def test_pdf_upload_validation_checks_extension_type_signature_and_size():
    assert safe_pdf_filename("../../signed agreement.pdf") == "signed agreement.pdf"
    assert safe_pdf_filename(r"C:\\temp\\signed.pdf") == "signed.pdf"
    assert (
        validate_pdf_upload("contract.pdf", "application/pdf", b"%PDF-1.7 file") == "contract.pdf"
    )

    with pytest.raises(ValidationError, match="Only PDF"):
        validate_pdf_upload("contract.txt", "application/pdf", b"%PDF-1.7 file")
    with pytest.raises(ValidationError, match="valid PDF"):
        validate_pdf_upload("contract.pdf", "application/pdf", b"not a pdf")
    with pytest.raises(AppError) as oversize:
        validate_pdf_upload(
            "contract.pdf", "application/pdf", b"%PDF-" + b"x" * MAX_ATTACHMENT_BYTES
        )
    assert oversize.value.status_code == 413
    assert oversize.value.code == "PAYLOAD_TOO_LARGE"


def _scope(headers=(), path="/api/v1/contracts/123/attachments/upload"):
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": list(headers),
        "server": ("localhost", 8080),
        "client": ("127.0.0.1", 12345),
    }


@pytest.mark.asyncio
async def test_gateway_rejects_upload_content_length_before_reading_body():
    downstream_called = False
    messages = []

    async def downstream(scope, receive, send):
        nonlocal downstream_called
        downstream_called = True

    async def receive():
        raise AssertionError(
            "Body should not be read when Content-Length already exceeds the limit"
        )

    async def send(message):
        messages.append(message)

    middleware = UploadSizeLimitMiddleware(downstream, max_bytes=8)
    await middleware(_scope([(b"content-length", b"9")]), receive, send)

    assert not downstream_called
    assert messages[0]["status"] == 413


@pytest.mark.asyncio
async def test_gateway_bounds_chunked_uploads_before_proxying():
    downstream_called = False
    messages = []
    body_parts = iter(
        [
            {"type": "http.request", "body": b"12345", "more_body": True},
            {"type": "http.request", "body": b"67890", "more_body": False},
        ]
    )

    async def downstream(scope, receive, send):
        nonlocal downstream_called
        downstream_called = True

    async def receive():
        return next(body_parts)

    async def send(message):
        messages.append(message)

    middleware = UploadSizeLimitMiddleware(downstream, max_bytes=8)
    await middleware(_scope(), receive, send)

    assert not downstream_called
    assert messages[0]["status"] == 413


@pytest.mark.asyncio
async def test_internal_service_rejects_oversized_body_before_auth_buffers_it():
    downstream_called = False
    messages = []

    async def downstream(scope, receive, send):
        nonlocal downstream_called
        downstream_called = True

    async def receive():
        raise AssertionError(
            "Body should not be read when Content-Length already exceeds the limit"
        )

    async def send(message):
        messages.append(message)

    middleware = RequestBodyLimitMiddleware(downstream, max_api_bytes=8, max_upload_bytes=16)
    scope = _scope(
        [(b"content-length", b"9")],
        path="/api/v1/contracts/abc",
    )
    await middleware(scope, receive, send)

    assert not downstream_called
    assert messages[0]["status"] == 413


@pytest.mark.asyncio
async def test_internal_service_bounds_chunked_uploads_before_auth_buffers_them():
    downstream_called = False
    messages = []
    body_parts = iter(
        [
            {"type": "http.request", "body": b"12345", "more_body": True},
            {"type": "http.request", "body": b"67890", "more_body": False},
        ]
    )

    async def downstream(scope, receive, send):
        nonlocal downstream_called
        downstream_called = True

    async def receive():
        return next(body_parts)

    async def send(message):
        messages.append(message)

    middleware = RequestBodyLimitMiddleware(downstream, max_api_bytes=8, max_upload_bytes=16)
    await middleware(_scope(path="/api/v1/contracts/abc"), receive, send)

    assert not downstream_called
    assert messages[0]["status"] == 413


def test_contract_upload_gets_larger_limit_than_general_api_request():
    from udpt_common.request_limits import request_body_limit

    assert (
        request_body_limit(
            "POST",
            "/api/v1/contracts/abc/attachments/upload",
            max_api_bytes=8,
            max_upload_bytes=16,
        )
        == 16
    )
    assert (
        request_body_limit(
            "POST",
            "/api/v1/contracts/abc",
            max_api_bytes=8,
            max_upload_bytes=16,
        )
        == 8
    )


def test_fedex_aiv_webhook_has_its_explicit_two_mib_limit():
    from udpt_common.request_limits import request_body_limit

    assert (
        request_body_limit(
            "POST",
            "/api/v1/webhooks/fedex/aiv",
            max_api_bytes=1024,
            max_upload_bytes=11 * 1024 * 1024,
        )
        == 2 * 1024 * 1024
    )
    assert (
        request_body_limit(
            "GET",
            "/api/v1/webhooks/fedex/aiv",
            max_api_bytes=1024,
            max_upload_bytes=11 * 1024 * 1024,
        )
        == 1024
    )


@pytest.mark.asyncio
async def test_body_limit_middleware_replays_valid_request_body_unchanged():
    observed_body = bytearray()

    async def downstream(scope, receive, send):
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                break
            observed_body.extend(message.get("body", b""))
            if not message.get("more_body", False):
                break

    async def receive():
        return {"type": "http.request", "body": b"valid", "more_body": False}

    async def send(message):
        return None

    middleware = RequestBodyLimitMiddleware(downstream, max_api_bytes=8, max_upload_bytes=16)
    await middleware(
        _scope([(b"content-length", b"5")], path="/api/v1/contracts/abc"),
        receive,
        send,
    )

    assert observed_body == b"valid"


@pytest.mark.asyncio
async def test_service_request_limit_runs_before_auth_body_buffering():
    app = FastAPI()
    install_service_auth(app, "contract-service")

    @app.post("/api/v1/contracts/abc")
    async def endpoint():
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/v1/contracts/abc", content=b"x" * (1024 * 1024 + 1))

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
