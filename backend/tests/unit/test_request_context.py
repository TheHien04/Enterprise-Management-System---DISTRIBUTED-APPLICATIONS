import asyncio
import logging
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from udpt_common.internal_auth import signed_internal_headers
from udpt_common.request_context import RequestContextMiddleware, get_request_id


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    @app.get("/request-id")
    async def request_id():
        return {"request_id": get_request_id()}

    return app


@pytest.mark.asyncio
async def test_request_id_is_preserved_and_exposed_to_the_response():
    expected = "7c613242-4bf2-4f61-9db3-e36f151d6145"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_app()), base_url="http://test"
    ) as client:
        response = await client.get("/request-id", headers={"X-Request-ID": expected})

    assert response.headers["x-request-id"] == expected
    assert response.json() == {"request_id": expected}


@pytest.mark.asyncio
async def test_request_log_contains_id_but_not_query_parameters(caplog):
    caplog.set_level(logging.INFO, logger="udpt_common.request_context")
    request_id = "7c613242-4bf2-4f61-9db3-e36f151d6145"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_app()), base_url="http://test"
    ) as client:
        response = await client.get(
            "/request-id?token=private-value", headers={"X-Request-ID": request_id}
        )

    assert response.status_code == 200
    assert request_id in caplog.text
    assert "/request-id" in caplog.text
    assert "private-value" not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("untrusted", ["bad request id", "not-a-uuid", "a" * 500])
async def test_invalid_request_ids_are_replaced_with_safe_uuids(untrusted: str):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_app()), base_url="http://test"
    ) as client:
        response = await client.get("/request-id", headers={"X-Request-ID": untrusted})

    actual = response.headers["x-request-id"]
    assert str(UUID(actual)) == actual
    assert response.json() == {"request_id": actual}
    assert untrusted not in actual


@pytest.mark.asyncio
async def test_concurrent_requests_keep_request_contexts_isolated():
    app = _app()
    request_ids = [
        "7c613242-4bf2-4f61-9db3-e36f151d6145",
        "63351528-d63d-4c9d-873e-45e3971bea77",
    ]
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        responses = await asyncio.gather(
            *(
                client.get("/request-id", headers={"X-Request-ID": request_id})
                for request_id in request_ids
            )
        )

    assert [response.json()["request_id"] for response in responses] == request_ids
    assert [response.headers["x-request-id"] for response in responses] == request_ids


@pytest.mark.asyncio
async def test_signed_service_call_propagates_the_current_request_id(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("INTERNAL_AUTH_SECRET", "request-context-test-secret-with-32-bytes")
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    @app.get("/signed-headers")
    async def signed_headers():
        return signed_internal_headers(
            "workflow-service", method="POST", path="/api/v1/workflows/start"
        )

    request_id = "7c613242-4bf2-4f61-9db3-e36f151d6145"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/signed-headers", headers={"X-Request-ID": request_id})

    assert response.json()["X-Request-ID"] == request_id
