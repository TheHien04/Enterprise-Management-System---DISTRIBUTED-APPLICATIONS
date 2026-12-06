import httpx
import pytest
from fastapi import Depends, FastAPI, File, UploadFile
from udpt_common.deps import get_request_user
from udpt_common.internal_auth import (
    sign_user_assertion,
    signed_internal_headers,
    verify_internal_service,
    verify_user_assertion,
)
from udpt_common.service_auth import install_service_auth, is_allowed_internal_call


class InMemoryNonceStore:
    def __init__(self):
        self.seen = set()

    async def set(self, key, _value, *, ex, nx):
        assert ex > 0
        if nx and key in self.seen:
            return None
        self.seen.add(key)
        return True

    async def aclose(self):
        return None


class UnavailableNonceStore:
    async def set(self, *_args, **_kwargs):
        raise ConnectionError("redis unavailable")

    async def aclose(self):
        return None


def test_user_assertion_rejects_tampering_and_stale_timestamps(monkeypatch):
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", "unit-test-gateway-assertion-secret")
    timestamp, signature = sign_user_assertion(
        "sale01", "SALES_STAFF", method="GET", path="/api/v1/contracts"
    )

    assert verify_user_assertion(
        "sale01", "SALES_STAFF", timestamp, signature, method="GET", path="/api/v1/contracts"
    )
    assert not verify_user_assertion(
        "sale02", "SALES_STAFF", timestamp, signature, method="GET", path="/api/v1/contracts"
    )
    assert not verify_user_assertion(
        "sale01", "ADMIN", timestamp, signature, method="GET", path="/api/v1/contracts"
    )
    assert not verify_user_assertion(
        "sale01", "SALES_STAFF", "1", signature, method="GET", path="/api/v1/contracts"
    )


def test_user_assertion_is_bound_to_the_target_service(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv(
        "GATEWAY_ASSERTION_KEY_WORKFLOW_SERVICE", "workflow-specific-assertion-secret-32chars"
    )
    monkeypatch.setenv(
        "GATEWAY_ASSERTION_KEY_BILLING_SERVICE", "billing-specific-assertion-secret-32chars"
    )
    timestamp, signature = sign_user_assertion(
        "sale01",
        "SALES_STAFF",
        method="GET",
        path="/api/v1/workflows/inbox?role=SALES_STAFF",
        target_service="workflow-service",
    )

    assert verify_user_assertion(
        "sale01",
        "SALES_STAFF",
        timestamp,
        signature,
        method="GET",
        path="/api/v1/workflows/inbox?role=SALES_STAFF",
        target_service="workflow-service",
    )
    assert not verify_user_assertion(
        "sale01",
        "SALES_STAFF",
        timestamp,
        signature,
        method="GET",
        path="/api/v1/workflows/inbox?role=SALES_STAFF",
        target_service="billing-service",
    )


def test_internal_service_assertion_is_signed_and_time_limited(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "unit-test-jwt-secret-long-enough-for-hmac")
    monkeypatch.setenv("INTERNAL_AUTH_SECRET", "unit-test-internal-secret-long-enough")
    monkeypatch.setenv("DEMO_MODE", "true")
    headers = signed_internal_headers(
        "workflow-service", method="POST", path="/api/v1/internal/workflow-status"
    )

    assert verify_internal_service(
        headers["X-Internal-Service"],
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="POST",
        path="/api/v1/internal/workflow-status",
    )
    assert not verify_internal_service(
        "billing-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="POST",
        path="/api/v1/internal/workflow-status",
    )


def test_esign_service_assertion_is_accepted_only_for_its_own_identity(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "unit-test-jwt-secret-long-enough-for-hmac")
    monkeypatch.setenv("INTERNAL_AUTH_SECRET", "unit-test-internal-secret-long-enough")
    monkeypatch.setenv("DEMO_MODE", "true")
    headers = signed_internal_headers(
        "esign-service", method="POST", path="/api/v1/internal/billing-sheets/abc/complete-esign"
    )

    assert verify_internal_service(
        "esign-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="POST",
        path="/api/v1/internal/billing-sheets/abc/complete-esign",
    )
    assert not verify_internal_service(
        "workflow-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="POST",
        path="/api/v1/internal/billing-sheets/abc/complete-esign",
    )


def test_internal_assertion_binds_query_and_uses_a_separate_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "unit-test-jwt-secret-long-enough-for-hmac")
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", "unit-test-gateway-assertion-secret")
    monkeypatch.setenv("INTERNAL_AUTH_SECRET", "unit-test-internal-secret-long-enough")
    monkeypatch.setenv("INTERNAL_AUTH_KEY_BILLING_SERVICE", "unit-test-internal-secret-long-enough")
    monkeypatch.setenv("DEMO_MODE", "false")
    user_timestamp, user_signature = sign_user_assertion(
        "sale01", "SALES_STAFF", method="GET", path="/api/v1/contracts"
    )
    headers = signed_internal_headers(
        "billing-service",
        method="GET",
        path="/api/v1/internal/appendices",
        query_params={"contract_code": "CTR-001"},
    )

    assert verify_internal_service(
        "billing-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="GET",
        path="/api/v1/internal/appendices?contract_code=CTR-001",
    )
    assert not verify_internal_service(
        "billing-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="GET",
        path="/api/v1/internal/appendices?contract_code=CTR-002",
    )
    monkeypatch.delenv("INTERNAL_AUTH_KEY_BILLING_SERVICE")
    assert not verify_internal_service(
        "billing-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="GET",
        path="/api/v1/internal/appendices?contract_code=CTR-001",
    )
    monkeypatch.setenv("INTERNAL_AUTH_KEY_BILLING_SERVICE", "unit-test-internal-secret-long-enough")

    monkeypatch.setenv("JWT_SECRET", "rotated-jwt-secret-long-enough-for-tests")
    assert verify_internal_service(
        "billing-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="GET",
        path="/api/v1/internal/appendices?contract_code=CTR-001",
    )
    assert verify_user_assertion(
        "sale01",
        "SALES_STAFF",
        user_timestamp,
        user_signature,
        method="GET",
        path="/api/v1/contracts",
    )
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", "rotated-gateway-assertion-secret-value")
    assert not verify_user_assertion(
        "sale01",
        "SALES_STAFF",
        user_timestamp,
        user_signature,
        method="GET",
        path="/api/v1/contracts",
    )


def test_internal_assertion_binds_json_body(monkeypatch):
    monkeypatch.setenv("INTERNAL_AUTH_SECRET", "unit-test-internal-secret-long-enough")
    monkeypatch.setenv("DEMO_MODE", "true")
    payload = {"workflow_status": "APPROVED", "document_id": "doc-1"}
    body = httpx.Request(
        "POST", "http://udpt.invalid/api/v1/internal/workflow-status", json=payload
    ).content
    headers = signed_internal_headers(
        "workflow-service",
        method="POST",
        path="/api/v1/internal/workflow-status",
        json_body=payload,
    )

    assert verify_internal_service(
        "workflow-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="POST",
        path="/api/v1/internal/workflow-status",
        body=body,
    )


def test_internal_assertion_binds_original_raw_webhook_body(monkeypatch):
    monkeypatch.setenv("INTERNAL_AUTH_SECRET", "unit-test-internal-secret-long-enough")
    monkeypatch.setenv("DEMO_MODE", "true")
    body = b'{ "event" : "shipment", "n": 1 }'
    headers = signed_internal_headers(
        "api-gateway",
        method="POST",
        path="/api/v1/webhooks/fedex/aiv",
        raw_body=body,
    )
    assert is_allowed_internal_call(
        "api-gateway", "operation-service", "POST", "/api/v1/webhooks/fedex/aiv"
    )
    assert not is_allowed_internal_call(
        "api-gateway", "operation-service", "GET", "/api/v1/webhooks/fedex/aiv"
    )

    assert verify_internal_service(
        headers["X-Internal-Service"],
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="POST",
        path="/api/v1/webhooks/fedex/aiv",
        body=body,
    )
    assert not verify_internal_service(
        headers["X-Internal-Service"],
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="POST",
        path="/api/v1/webhooks/fedex/aiv",
        body=body + b" ",
    )
    assert not verify_internal_service(
        "workflow-service",
        headers["X-Internal-Timestamp"],
        headers["X-Internal-Signature"],
        method="POST",
        path="/api/v1/internal/workflow-status",
        body=b'{"workflow_status":"REJECTED","document_id":"doc-1"}',
    )


def test_gateway_assertion_is_bound_to_method_and_path(monkeypatch):
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", "unit-test-gateway-assertion-secret")
    timestamp, signature = sign_user_assertion(
        "sale01", "SALES_STAFF", method="GET", path="/api/v1/contracts"
    )

    assert verify_user_assertion(
        "sale01", "SALES_STAFF", timestamp, signature, method="GET", path="/api/v1/contracts"
    )
    assert not verify_user_assertion(
        "sale01", "SALES_STAFF", timestamp, signature, method="DELETE", path="/api/v1/contracts"
    )
    assert not verify_user_assertion(
        "sale01", "SALES_STAFF", timestamp, signature, method="GET", path="/api/v1/billing-sheets"
    )

    query_target = "/api/v1/audit?entity_type=CONTRACT&entity_id=ctr-1"
    query_timestamp, query_signature = sign_user_assertion(
        "sale01", "SALES_STAFF", method="GET", path=query_target
    )
    assert verify_user_assertion(
        "sale01", "SALES_STAFF", query_timestamp, query_signature, method="GET", path=query_target
    )
    assert not verify_user_assertion(
        "sale01",
        "SALES_STAFF",
        query_timestamp,
        query_signature,
        method="GET",
        path="/api/v1/audit",
    )


def test_production_gateway_assertions_use_target_specific_keys(monkeypatch):
    billing_key = "unit-test-billing-gateway-key-long-enough"
    contract_key = "unit-test-contract-gateway-key-long-enough"
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY_BILLING_SERVICE", billing_key)
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY_CONTRACT_SERVICE", contract_key)
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", billing_key)
    timestamp, signature = sign_user_assertion(
        "sale01",
        "SALES_STAFF",
        method="GET",
        path="/api/v1/billing-sheets",
        target_service="billing-service",
    )

    assert verify_user_assertion(
        "sale01", "SALES_STAFF", timestamp, signature, method="GET", path="/api/v1/billing-sheets"
    )
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", contract_key)
    assert not verify_user_assertion(
        "sale01", "SALES_STAFF", timestamp, signature, method="GET", path="/api/v1/billing-sheets"
    )
    monkeypatch.delenv("GATEWAY_ASSERTION_KEY_BILLING_SERVICE")
    with pytest.raises(RuntimeError, match="GATEWAY_ASSERTION_KEY_BILLING_SERVICE"):
        sign_user_assertion(
            "sale01",
            "SALES_STAFF",
            method="GET",
            path="/api/v1/billing-sheets",
            target_service="billing-service",
        )


def test_service_policy_limits_direct_calls_to_required_routes():
    required_calls = [
        ("contract-service", "workflow-service", "POST", "/api/v1/workflows/start"),
        ("pricing-service", "workflow-service", "POST", "/api/v1/workflows/start"),
        ("billing-service", "workflow-service", "POST", "/api/v1/workflows/start"),
        ("workflow-service", "contract-service", "POST", "/api/v1/internal/workflow-status"),
        (
            "operation-service",
            "contract-service",
            "POST",
            "/api/v1/internal/customer-portal-accounts/resolve",
        ),
        ("workflow-service", "pricing-service", "POST", "/api/v1/internal/workflow-status"),
        ("workflow-service", "billing-service", "POST", "/api/v1/internal/workflow-status"),
        ("contract-service", "notification-service", "POST", "/api/v1/notifications"),
        ("contract-service", "pricing-service", "GET", "/api/v1/price-lists"),
        ("contract-service", "billing-service", "GET", "/api/v1/billing-sheets"),
        ("pricing-service", "billing-service", "GET", "/api/v1/billing-sheets"),
        ("billing-service", "contract-service", "GET", "/api/v1/contracts"),
        ("billing-service", "contract-service", "GET", "/api/v1/internal/appendices"),
        ("billing-service", "operation-service", "GET", "/api/v1/periods"),
        ("billing-service", "operation-service", "GET", "/api/v1/volumes"),
        ("billing-service", "pricing-service", "GET", "/api/v1/price-lists"),
        ("billing-service", "esign-service", "POST", "/api/v1/signing-sessions/start"),
        (
            "esign-service",
            "billing-service",
            "POST",
            "/api/v1/internal/billing-sheets/123/complete-esign",
        ),
    ]
    assert all(is_allowed_internal_call(*call) for call in required_calls)
    assert all(
        is_allowed_internal_call(service, "audit-service", "POST", "/api/v1/audit")
        for service in {
            "billing-service",
            "contract-service",
            "esign-service",
            "operation-service",
            "pricing-service",
            "workflow-service",
        }
    )
    assert not is_allowed_internal_call(
        "billing-service", "workflow-service", "DELETE", "/api/v1/workflows/start"
    )
    assert not is_allowed_internal_call(
        "notification-service", "billing-service", "GET", "/api/v1/billing-sheets"
    )
    assert not is_allowed_internal_call(
        "operation-service",
        "contract-service",
        "GET",
        "/api/v1/internal/customer-portal-accounts/resolve",
    )
    assert not is_allowed_internal_call(
        "operation-service", "contract-service", "POST", "/api/v1/internal/customers"
    )


@pytest.mark.asyncio
async def test_service_middleware_denies_unsigned_and_wrong_target_requests(monkeypatch):
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", "unit-test-gateway-assertion-secret")
    monkeypatch.setenv("INTERNAL_AUTH_SECRET", "unit-test-internal-secret-long-enough")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(
        "udpt_common.service_auth.redis_async.from_url",
        lambda *_args, **_kwargs: InMemoryNonceStore(),
    )
    app = FastAPI()
    install_service_auth(app, "workflow-service")

    @app.get("/api/v1/workflows/start")
    async def start():
        return {"ok": True}

    @app.post("/api/v1/workflows/start")
    async def start_internal():
        return {"ok": True}

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/health/outbox")
    async def outbox_health():
        return {"pending_outbox_events": 0}

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/health/outbox")).status_code == 200
        assert (await client.get("/api/v1/workflows/start")).status_code == 403

        timestamp, signature = sign_user_assertion(
            "sale01", "SALES_STAFF", method="GET", path="/api/v1/workflows/start"
        )
        gateway_headers = {
            "X-User-Id": "sale01",
            "X-User-Roles": "SALES_STAFF",
            "X-UDPT-User-Timestamp": timestamp,
            "X-UDPT-User-Signature": signature,
        }
        assert (
            await client.get("/api/v1/workflows/start", headers=gateway_headers)
        ).status_code == 200
        assert (
            await client.get("/api/v1/workflows/start", headers=gateway_headers)
        ).status_code == 403

        internal_headers = signed_internal_headers(
            "contract-service", method="POST", path="/api/v1/workflows/start"
        )
        assert (
            await client.post("/api/v1/workflows/start", headers=internal_headers)
        ).status_code == 200
        assert (
            await client.get("/api/v1/workflows/start", headers=internal_headers)
        ).status_code == 403
        wrong_caller_headers = signed_internal_headers(
            "notification-service", method="POST", path="/api/v1/workflows/start"
        )
        assert (
            await client.post("/api/v1/workflows/start", headers=wrong_caller_headers)
        ).status_code == 403


@pytest.mark.asyncio
async def test_assertions_bind_json_body_without_consuming_it(monkeypatch):
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", "unit-test-gateway-assertion-secret")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(
        "udpt_common.service_auth.redis_async.from_url",
        lambda *_args, **_kwargs: InMemoryNonceStore(),
    )
    app = FastAPI()
    install_service_auth(app, "contract-service")

    @app.post("/api/v1/contracts")
    async def create_contract(payload: dict, user=Depends(get_request_user)):
        return {"payload": payload, "user_id": user.user_id}

    body = httpx.Request(
        "POST", "http://udpt.invalid/api/v1/contracts", json={"code": "CTR-001"}
    ).content
    timestamp, signature = sign_user_assertion(
        "sale01",
        "SALES_STAFF",
        method="POST",
        path="/api/v1/contracts",
        body=body,
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/contracts",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-User-Id": "sale01",
                "X-User-Roles": "SALES_STAFF",
                "X-UDPT-User-Timestamp": timestamp,
                "X-UDPT-User-Signature": signature,
            },
        )
    assert response.status_code == 200
    assert response.json() == {"payload": {"code": "CTR-001"}, "user_id": "sale01"}


@pytest.mark.asyncio
async def test_multipart_user_assertion_preserves_upload_stream(monkeypatch):
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", "unit-test-gateway-assertion-secret")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(
        "udpt_common.service_auth.redis_async.from_url",
        lambda *_args, **_kwargs: InMemoryNonceStore(),
    )
    app = FastAPI()
    install_service_auth(app, "operation-service")

    @app.post("/api/v1/operations/shipments/{shipment_id}/documents")
    async def upload_document(
        shipment_id: str,
        file: UploadFile = File(...),
        user=Depends(get_request_user),
    ):
        return {
            "shipment_id": shipment_id,
            "filename": file.filename,
            "content": (await file.read()).decode(),
            "user_id": user.user_id,
        }

    unsigned = httpx.Request(
        "POST",
        "http://test/api/v1/operations/shipments/shp-001/documents",
        data={"document_type": "BILL_OF_LADING"},
        files={"file": ("bill.pdf", b"%PDF-1.4 sample", "application/pdf")},
    )
    body = unsigned.read()
    timestamp, signature = sign_user_assertion(
        "ops01",
        "OPERATIONS",
        method="POST",
        path="/api/v1/operations/shipments/shp-001/documents",
        target_service="operation-service",
        body=body,
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/operations/shipments/shp-001/documents",
            content=body,
            headers={
                "Content-Type": unsigned.headers["content-type"],
                "X-User-Id": "ops01",
                "X-User-Roles": "OPERATIONS",
                "X-UDPT-User-Timestamp": timestamp,
                "X-UDPT-User-Signature": signature,
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "shipment_id": "shp-001",
        "filename": "bill.pdf",
        "content": "%PDF-1.4 sample",
        "user_id": "ops01",
    }


@pytest.mark.asyncio
async def test_service_auth_fails_closed_when_replay_store_is_unavailable(monkeypatch):
    monkeypatch.setenv("GATEWAY_ASSERTION_KEY", "unit-test-gateway-assertion-secret")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(
        "udpt_common.service_auth.redis_async.from_url",
        lambda *_args, **_kwargs: UnavailableNonceStore(),
    )
    app = FastAPI()
    install_service_auth(app, "contract-service")

    @app.get("/api/v1/contracts")
    async def list_contracts():
        return {"ok": True}

    timestamp, signature = sign_user_assertion(
        "sale01", "SALES_STAFF", method="GET", path="/api/v1/contracts"
    )
    headers = {
        "X-User-Id": "sale01",
        "X-User-Roles": "SALES_STAFF",
        "X-UDPT-User-Timestamp": timestamp,
        "X-UDPT-User-Signature": signature,
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/contracts", headers=headers)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AUTH_REPLAY_STORE_UNAVAILABLE"
