import base64
import hashlib
import hmac
import importlib
import sys
from pathlib import Path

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
    async def incr(self, _key: str) -> int:
        return 1

    async def expire(self, _key: str, _seconds: int) -> bool:
        return True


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


async def _async_result(value):
    return value
