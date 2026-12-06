import asyncio
import base64
import hashlib
import hmac
import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, HTTPException, Request

ROOT = Path(__file__).resolve().parents[3]
GATEWAY_PACKAGE = str(ROOT / "backend/gateway")
sys.path.insert(0, GATEWAY_PACKAGE)
main = importlib.import_module("app.main")
# Other service tests also import their service package as `app`; release the
# temporary top-level alias after retaining this gateway module reference.
for module_name in tuple(sys.modules):
    if module_name == "app" or module_name.startswith("app."):
        del sys.modules[module_name]
sys.path.remove(GATEWAY_PACKAGE)

TOKEN = "TestFedExAIVSecurityToken-123456"


def make_request(body: bytes, signature: str = "") -> Request:
    body_sent = False

    async def receive():
        nonlocal body_sent
        if body_sent:
            return {"type": "http.disconnect"}
        body_sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/v1/webhooks/fedex/aiv",
        "raw_path": b"/api/v1/webhooks/fedex/aiv",
        "query_string": b"",
        "headers": [
            (b"content-type", b"application/json"),
            (b"fdx-signature", signature.encode()),
        ],
        "server": ("localhost", 8080),
        "client": ("203.0.113.10", 12345),
    }
    return Request(scope, receive)


def make_signature(body: bytes) -> str:
    digest = hmac.new(TOKEN.encode(), body, hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


class FakeRedis:
    def __init__(self):
        self.calls = []

    async def eval(self, script: str, key_count: int, key: str, window_seconds: int) -> int:
        self.calls.append((script, key_count, key, window_seconds))
        return 1


@pytest.mark.asyncio
async def test_gateway_lifespan_opens_and_closes_shared_upstream_client():
    application = FastAPI()

    async with main.lifespan(application):
        client = application.state.upstream_client
        assert not client.is_closed
        assert client.timeout.connect == 3.0
        assert client.timeout.pool == 2.0

    assert client.is_closed


@pytest.mark.asyncio
async def test_gateway_lifespan_closes_redis_pool(monkeypatch):
    application = FastAPI()

    class FakeRedisClient:
        closed = False

        async def aclose(self):
            self.closed = True

    client = FakeRedisClient()
    monkeypatch.setattr(main, "_redis", client)

    async with main.lifespan(application):
        assert not client.closed

    assert client.closed
    assert main._redis is None


@pytest.mark.asyncio
async def test_fedex_aiv_rejects_bad_signature_before_rate_limit_or_forward(monkeypatch):
    monkeypatch.setattr(main.settings, "fedex_webhook_security_token", TOKEN)

    async def unexpected_redis():
        raise AssertionError("Invalid signature must be rejected before using Redis")

    monkeypatch.setattr(main, "get_redis", unexpected_redis)

    with pytest.raises(HTTPException) as error:
        await main.receive_fedex_aiv_webhook(make_request(b'{"scanEvent":{}}', "bad"))

    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_fedex_aiv_forwards_exact_signed_body_over_internal_service_auth(monkeypatch):
    body = b'{ "scanEvent": { "eventCreateTime": "2026-11-29T08:00:00Z" } }'
    monkeypatch.setattr(main.settings, "fedex_webhook_security_token", TOKEN)
    monkeypatch.setattr(main, "get_redis", lambda: _async_result(FakeRedis()))
    captured: dict[str, object] = {}

    class FakeUpstreamClient:
        async def post(self, url, *, content, headers, timeout):
            assert timeout.connect == 2.0
            captured.update(url=url, body=content, headers=headers)
            return httpx.Response(202, json={"accepted": True})

    request = make_request(body, make_signature(body))
    request.scope["app"] = type("TestApplication", (), {"state": type("TestState", (), {})()})()
    request.app.state.upstream_client = FakeUpstreamClient()
    response = await main.receive_fedex_aiv_webhook(request)

    assert response.status_code == 202
    assert captured["body"] == body
    assert str(captured["url"]).endswith("/api/v1/webhooks/fedex/aiv")
    assert captured["headers"]["X-Internal-Service"] == "api-gateway"
    assert captured["headers"]["X-Internal-Signature"]


@pytest.mark.asyncio
async def test_rate_limit_uses_one_atomic_redis_script():
    store = FakeRedis()

    count = await main._increment_rate_limit("rate:test", window_seconds=30, store=store)

    assert count == 1
    assert len(store.calls) == 1
    script, key_count, key, window_seconds = store.calls[0]
    assert "redis.call('INCR', KEYS[1])" in script
    assert "redis.call('EXPIRE', KEYS[1], ARGV[1])" in script
    assert key_count == 1
    assert key == "rate:test"
    assert window_seconds == 30


@pytest.mark.asyncio
async def test_rate_limit_maps_redis_outage_to_service_unavailable():
    class UnavailableRedis:
        async def eval(self, *_args):
            raise main.redis.ConnectionError("unavailable")

    with pytest.raises(HTTPException) as error:
        await main._increment_rate_limit("rate:test", store=UnavailableRedis())

    assert error.value.status_code == 503


@pytest.mark.asyncio
async def test_slow_redis_operation_times_out_as_service_unavailable(monkeypatch):
    monkeypatch.setattr(main, "_REDIS_OPERATION_TIMEOUT_SECONDS", 0.001)

    with pytest.raises(HTTPException) as error:
        await main._redis_call(asyncio.sleep(1), context="test operation")

    assert error.value.status_code == 503


def test_idempotency_cache_replays_204_without_a_response_body():
    cached = json.dumps(
        {
            "status": 204,
            "body_base64": "",
            "content_type": "application/json",
            "headers": {},
            "fingerprint": "request-fingerprint",
        }
    )

    response = main._cached_idempotency_response(cached, "request-fingerprint")

    assert response.status_code == 204
    assert response.body == b""
    assert "content-type" not in response.headers


def test_idempotency_cache_preserves_binary_response_bytes_and_safe_headers():
    cached = json.dumps(
        {
            "status": 200,
            "body_base64": base64.b64encode(b"\x00\xffpdf").decode("ascii"),
            "content_type": "application/pdf",
            "headers": {
                "content-disposition": "attachment; filename=doc.pdf",
                "x-untrusted-header": "discarded",
            },
            "fingerprint": "request-fingerprint",
        }
    )

    response = main._cached_idempotency_response(cached, "request-fingerprint")

    assert response.body == b"\x00\xffpdf"
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == "attachment; filename=doc.pdf"
    assert "x-untrusted-header" not in response.headers


def test_idempotency_cache_rejects_reused_key_with_another_request_fingerprint():
    with pytest.raises(HTTPException) as error:
        main._cached_idempotency_response(
            json.dumps({"status": 200, "fingerprint": "original"}), "different"
        )

    assert error.value.status_code == 409


@pytest.mark.asyncio
async def test_gateway_proxy_strips_bodies_from_no_content_responses(monkeypatch):
    class FakeUpstreamClient:
        async def request(self, *_args, **_kwargs):
            return httpx.Response(
                204, content=b"invalid-body", headers={"content-type": "application/json"}
            )

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "PUT",
            "scheme": "http",
            "path": "/api/v1/operations/shipments/ship-1",
            "raw_path": b"/api/v1/operations/shipments/ship-1",
            "query_string": b"",
            "headers": [],
            "server": ("localhost", 8080),
            "client": ("127.0.0.1", 12345),
        },
        receive,
    )
    request.scope["app"] = SimpleNamespace(
        state=SimpleNamespace(upstream_client=FakeUpstreamClient())
    )
    monkeypatch.setattr(main, "is_authorized_proxy_request", lambda **_kwargs: True)
    monkeypatch.setattr(main, "get_redis", lambda: _async_result(FakeRedis()))
    monkeypatch.setattr(main, "sign_user_assertion", lambda *_args, **_kwargs: ("ts", "signature"))

    response = await main._proxy_to_service(
        "operations", "shipments/ship-1", request, {"sub": "user-1", "roles": ["OPERATIONS"]}
    )

    assert response.status_code == 204
    assert response.body == b""
    assert "content-type" not in response.headers


async def _async_result(value):
    return value
