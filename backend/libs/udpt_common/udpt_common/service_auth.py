"""Request authentication for direct traffic to internal service APIs."""

from __future__ import annotations

import logging
import os
from fnmatch import fnmatchcase

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis import asyncio as redis_async

from udpt_common.internal_auth import (
    ASSERTION_TTL_SECONDS,
    assertion_nonce,
    verify_internal_service,
    verify_user_assertion,
)
from udpt_common.request_context import RequestContextMiddleware
from udpt_common.request_limits import RequestBodyLimitMiddleware

logger = logging.getLogger(__name__)

# Direct service calls are limited by caller, receiver, verb, and route. Keep this
# list in sync with the outbound HTTP calls in the service layer.
_INTERNAL_CALLS: set[tuple[str, str, str, str]] = {
    ("api-gateway", "operation-service", "POST", "/api/v1/webhooks/reefer-devices/*/readings"),
    ("api-gateway", "operation-service", "POST", "/api/v1/webhooks/fedex/aiv"),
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
        "/api/v1/internal/billing-sheets/*/complete-esign",
    ),
}

_AUDIT_WRITERS = {
    "billing-service",
    "contract-service",
    "esign-service",
    "operation-service",
    "pricing-service",
    "workflow-service",
}


def is_allowed_internal_call(caller: str, target: str, method: str, path: str) -> bool:
    method = method.upper()
    if target == "audit-service" and caller in _AUDIT_WRITERS:
        return method == "POST" and path == "/api/v1/audit"
    return any(
        allowed_caller == caller
        and allowed_target == target
        and allowed_method == method
        and fnmatchcase(path, allowed_path)
        for allowed_caller, allowed_target, allowed_method, allowed_path in _INTERNAL_CALLS
    )


def _is_health_probe(request: Request) -> bool:
    path = request.url.path
    # Service health contains only operational metadata; it is not routed through
    # the public gateway and is used by the cluster/operator's health probes.
    return request.method == "GET" and (
        path in {"/health", "/health/outbox"} or path.startswith("/api/v1/health")
    )


async def _consume_assertion_nonce(store, service_name: str, kind: str, signature: str | None):
    nonce = assertion_nonce(signature)
    if not nonce:
        return False
    try:
        return bool(
            await store.set(
                f"udpt:assertion-nonce:{service_name}:{kind}:{nonce}",
                "1",
                ex=ASSERTION_TTL_SECONDS + 5,
                nx=True,
            )
        )
    except Exception as exc:
        logger.warning("Assertion replay cache unavailable error_type=%s", type(exc).__name__)
        return None


def install_service_auth(app: FastAPI, service_name: str) -> None:
    """Require a gateway assertion or an allowlisted signed service request."""
    nonce_store = redis_async.from_url(
        os.getenv("REDIS_URL", "redis://redis:6379/0"), decode_responses=True
    )
    app.state.assertion_nonce_store = nonce_store
    app.router.add_event_handler("shutdown", nonce_store.aclose)

    def reject_assertion(*, unavailable: bool = False):
        if unavailable:
            return JSONResponse(
                status_code=503,
                content={
                    "success": False,
                    "error": {
                        "code": "AUTH_REPLAY_STORE_UNAVAILABLE",
                        "message": "Authentication service temporarily unavailable",
                    },
                },
            )
        return JSONResponse(
            status_code=403,
            content={
                "success": False,
                "error": {"code": "FORBIDDEN", "message": "Trusted request assertion required"},
            },
        )

    @app.middleware("http")
    async def authenticate_service_request(request: Request, call_next):
        if _is_health_probe(request):
            return await call_next(request)

        headers = request.headers
        body = await request.body()
        user_id = headers.get("x-user-id", "")
        roles = headers.get("x-user-roles", "")
        user_signature = headers.get("x-udpt-user-signature")
        if verify_user_assertion(
            user_id,
            roles,
            headers.get("x-udpt-user-timestamp"),
            user_signature,
            method=request.method,
            path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
            target_service=service_name,
            body=body,
        ):
            accepted = await _consume_assertion_nonce(
                nonce_store, service_name, "user", user_signature
            )
            if accepted:
                request.state.udpt_authenticated_user = (user_id, roles)
                return await call_next(request)
            return reject_assertion(unavailable=accepted is None)

        caller = headers.get("x-internal-service", "")
        if is_allowed_internal_call(
            caller, service_name, request.method, request.url.path
        ) and verify_internal_service(
            caller,
            headers.get("x-internal-timestamp"),
            headers.get("x-internal-signature"),
            method=request.method,
            path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
            body=body,
        ):
            signature = headers.get("x-internal-signature")
            accepted = await _consume_assertion_nonce(
                nonce_store, service_name, f"service:{caller}", signature
            )
            if accepted:
                return await call_next(request)
            return reject_assertion(unavailable=accepted is None)

        return reject_assertion()

    # This ASGI middleware is installed last so it wraps the request before the
    # BaseHTTPMiddleware above can call request.body() and allocate the payload.
    app.add_middleware(RequestBodyLimitMiddleware)
    app.add_middleware(RequestContextMiddleware)
