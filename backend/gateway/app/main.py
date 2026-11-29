import asyncio
import hashlib
import json
import logging
import secrets
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import httpx
import redis.asyncio as redis
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from udpt_common.exceptions import AppError
from udpt_common.internal_auth import sign_user_assertion, signed_internal_headers
from udpt_common.request_context import RequestContextMiddleware, get_request_id

from app.api import admin, auth, health, observability
from app.core.config import settings
from app.core.deps import get_current_user
from app.core.fedex_webhook_auth import verify_fedex_signature
from app.core.rbac import is_authorized_proxy_request
from app.middleware import MAX_UPLOAD_REQUEST_BYTES, UploadSizeLimitMiddleware


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Reuse bounded upstream connections instead of opening a pool per request."""
    application.state.upstream_client = httpx.AsyncClient(
        timeout=httpx.Timeout(30.0, connect=3.0, pool=2.0),
        limits=httpx.Limits(max_connections=200, max_keepalive_connections=40),
    )
    try:
        yield
    finally:
        await application.state.upstream_client.aclose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    # Avoid 307 slash redirects on collection POSTs — browsers drop CORS on redirect
    # and Create buttons appear to do nothing (Failed to fetch).
    redirect_slashes=False,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Idempotency-Key", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(UploadSizeLimitMiddleware, max_bytes=MAX_UPLOAD_REQUEST_BYTES)
app.add_middleware(RequestContextMiddleware)

SERVICE_MAP: dict[str, tuple[str, str]] = {
    "customers": (settings.contract_service_url, "customers"),
    "contracts": (settings.contract_service_url, "contracts"),
    # pricing/operations/billing/esign keep empty prefix — upstream routes are
    # /api/v1/price-lists, /api/v1/periods, /api/v1/billing-sheets, /api/v1/signing-sessions
    "pricing": (settings.pricing_service_url, ""),
    "operations": (settings.operation_service_url, ""),
    "billing": (settings.billing_service_url, ""),
    # workflows/notifications/audit share the gateway segment name as upstream prefix
    "workflows": (settings.workflow_service_url, "workflows"),
    "notifications": (settings.notification_service_url, "notifications"),
    "audit": (settings.audit_service_url, "audit"),
    "esign": (settings.esign_service_url, ""),
}

SERVICE_AUTH_TARGETS = {
    "customers": "contract-service",
    "contracts": "contract-service",
    "pricing": "pricing-service",
    "operations": "operation-service",
    "billing": "billing-service",
    "workflows": "workflow-service",
    "notifications": "notification-service",
    "audit": "audit-service",
    "esign": "esign-service",
}

_redis: redis.Redis | None = None
logger = logging.getLogger(__name__)


async def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.from_url(settings.redis_url, decode_responses=True)
    return _redis


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": getattr(exc, "details", {}),
            },
        },
    )


app.include_router(health.router, tags=["Health"])
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Auth"])
app.include_router(admin.router, prefix="/api/v1", tags=["Admin"])
app.include_router(observability.router, prefix="/api/v1")


async def _proxy_to_service(
    service: str,
    path: str,
    request: Request,
    user: dict,
):
    if service not in SERVICE_MAP:
        raise HTTPException(status_code=404, detail=f"Unknown service: {service}")

    if not is_authorized_proxy_request(
        service=service,
        path=path,
        method=request.method,
        roles=user.get("roles") or [],
        user_id=str(user.get("sub", "")),
        query=request.query_params,
        demo_mode=settings.demo_mode,
    ):
        raise HTTPException(status_code=403, detail="Insufficient role for this resource")

    r = await get_redis()
    rate_key = f"rate:{user.get('sub')}:{int(time.time() // 60)}"
    count = await r.incr(rate_key)
    if count == 1:
        await r.expire(rate_key, 60)
    if count > settings.rate_limit_per_minute:
        raise HTTPException(status_code=429, detail="Rate limit exceeded — try again shortly")

    idempotency_key = request.headers.get("X-Idempotency-Key")
    body = await request.body()
    fingerprint = hashlib.sha256(
        b"\0".join(
            [
                request.method.encode(),
                path.encode(),
                request.url.query.encode(),
                body,
            ]
        )
    ).hexdigest()
    cache_key = None
    lock_key = None
    lock_token = None
    if idempotency_key and request.method in {"POST", "PUT", "PATCH"}:
        key_digest = hashlib.sha256(idempotency_key.encode()).hexdigest()
        cache_key = f"idempotency:{user.get('sub')}:{service}:{path}:{key_digest}"
        lock_key = f"{cache_key}:lock"
        r = await get_redis()
        cached = await r.get(cache_key)
        if cached:
            payload = json.loads(cached)
            if payload.get("fingerprint") != fingerprint:
                raise HTTPException(
                    status_code=409, detail="Idempotency key was already used for another request"
                )
            return JSONResponse(status_code=payload["status"], content=payload["body"])
        lock_token = secrets.token_urlsafe(24)
        acquired = await r.set(lock_key, lock_token, ex=60, nx=True)
        if not acquired:
            for _ in range(100):
                await asyncio.sleep(0.1)
                cached = await r.get(cache_key)
                if cached:
                    payload = json.loads(cached)
                    if payload.get("fingerprint") != fingerprint:
                        raise HTTPException(
                            status_code=409,
                            detail="Idempotency key was already used for another request",
                        )
                    return JSONResponse(status_code=payload["status"], content=payload["body"])
                if not await r.exists(lock_key):
                    acquired = await r.set(lock_key, lock_token, ex=60, nx=True)
                    if acquired:
                        break
            if not acquired:
                raise HTTPException(
                    status_code=409, detail="Request with this idempotency key is still in progress"
                )

    base_url, prefix = SERVICE_MAP[service]
    # Collection roots must NOT use a trailing slash: with redirect_slashes=False on
    # upstream services, `/customers/` 404s while `/customers` succeeds.
    if prefix:
        target_url = f"{base_url}/api/v1/{prefix}" + (f"/{path}" if path else "")
    else:
        target_url = f"{base_url}/api/v1/{path}" if path else f"{base_url}/api/v1"

    role_value = ",".join(user.get("roles", []))
    forwarded_params = list(request.query_params.multi_items())
    forwarded_query = str(httpx.QueryParams(forwarded_params))
    request_target = urlsplit(target_url).path
    if forwarded_query:
        request_target = f"{request_target}?{forwarded_query}"
    assertion_timestamp, assertion_signature = sign_user_assertion(
        str(user.get("sub", "")),
        role_value,
        method=request.method,
        path=request_target,
        target_service=SERVICE_AUTH_TARGETS[service],
        body=body,
    )
    headers = {
        "X-User-Id": str(user.get("sub", "")),
        "X-User-Roles": role_value,
        "X-UDPT-User-Timestamp": assertion_timestamp,
        "X-UDPT-User-Signature": assertion_signature,
    }
    request_id = get_request_id()
    if request_id:
        headers["X-Request-ID"] = request_id
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]
    if idempotency_key:
        headers["X-Idempotency-Key"] = idempotency_key

    try:
        response = await request.app.state.upstream_client.request(
            request.method,
            target_url,
            params=forwarded_params,
            content=body,
            headers=headers,
        )

        if cache_key and response.status_code < 500:
            try:
                body_json = response.json()
            except Exception:
                body_json = {"raw": response.text}
            r = await get_redis()
            await r.setex(
                cache_key,
                86400,
                json.dumps(
                    {"status": response.status_code, "body": body_json, "fingerprint": fingerprint}
                ),
            )

    except httpx.TimeoutException:
        logger.warning("Upstream service timed out: service=%s", service)
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "error": {
                    "code": "UPSTREAM_TIMEOUT",
                    "message": "A downstream service did not respond in time",
                },
            },
        )
    except httpx.RequestError as exc:
        logger.warning(
            "Upstream service request failed: service=%s error=%s",
            service,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "error": {
                    "code": "UPSTREAM_UNAVAILABLE",
                    "message": "A downstream service is temporarily unavailable",
                },
            },
        )
    finally:
        if lock_key and lock_token:
            r = await get_redis()
            if await r.get(lock_key) == lock_token:
                await r.delete(lock_key)

    return Response(
        content=response.content,
        status_code=response.status_code,
        media_type=response.headers.get("content-type"),
    )


@app.post("/api/v1/webhooks/reefer-devices/{device_id}/readings")
async def proxy_reefer_device_webhook(device_id: str, request: Request):
    """Forward device bearer-token requests through the normal signed service boundary."""
    raw_body = await request.body()
    if len(raw_body) > 16_384:
        raise HTTPException(status_code=413, detail="Sensor payload is too large")
    try:
        payload = json.loads(raw_body)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON object required")

    body = httpx.Request("POST", "http://udpt.invalid", json=payload).content
    client_ip = request.client.host if request.client else "unknown"
    rate_bucket = int(time.time() // 60)
    rate_store = await get_redis()
    rate_key = f"rate:reefer-webhook:{client_ip}:{rate_bucket}"
    count = await rate_store.incr(rate_key)
    if count == 1:
        await rate_store.expire(rate_key, 60)
    if count > 120:
        raise HTTPException(status_code=429, detail="Sensor webhook rate limit exceeded")

    upstream_path = f"/api/v1/webhooks/reefer-devices/{device_id}/readings"
    headers = signed_internal_headers(
        "api-gateway", method="POST", path=upstream_path, json_body=payload
    )
    headers["Content-Type"] = "application/json"
    bearer = request.headers.get("authorization")
    if bearer:
        headers["Authorization"] = bearer
    try:
        response = await request.app.state.upstream_client.post(
            f"{settings.operation_service_url}{upstream_path}",
            content=body,
            headers=headers,
            timeout=httpx.Timeout(10.0, connect=2.0, pool=2.0),
        )
    except httpx.TimeoutException:
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "error": {
                    "code": "UPSTREAM_TIMEOUT",
                    "message": "Operations service did not respond in time",
                },
            },
        )
    except httpx.RequestError as exc:
        logger.warning("Reefer webhook forward failed error_type=%s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "error": {
                    "code": "UPSTREAM_UNAVAILABLE",
                    "message": "Operations service is temporarily unavailable",
                },
            },
        )
    return Response(
        content=response.content,
        status_code=response.status_code,
        media_type=response.headers.get("content-type"),
    )


@app.post("/api/v1/webhooks/fedex/aiv")
async def receive_fedex_aiv_webhook(request: Request):
    """Authenticate FedEx AIV on the raw body, then relay it over signed service auth."""
    security_token = settings.fedex_webhook_security_token
    if not security_token:
        raise HTTPException(status_code=503, detail="FedEx webhook is not configured")

    raw_body = await request.body()
    if not raw_body or len(raw_body) > 2_097_152:
        raise HTTPException(
            status_code=413 if raw_body else 400, detail="Invalid webhook body size"
        )

    supplied_signature = request.headers.get("fdx-signature", "")
    if not verify_fedex_signature(raw_body, supplied_signature, security_token):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON object required")

    client_ip = request.client.host if request.client else "unknown"
    rate_bucket = int(time.time() // 60)
    rate_store = await get_redis()
    rate_key = f"rate:fedex-aiv:{client_ip}:{rate_bucket}"
    count = await rate_store.incr(rate_key)
    if count == 1:
        await rate_store.expire(rate_key, 60)
    if count > 600:
        raise HTTPException(status_code=429, detail="Webhook rate limit exceeded")

    upstream_path = "/api/v1/webhooks/fedex/aiv"
    headers = signed_internal_headers(
        "api-gateway", method="POST", path=upstream_path, raw_body=raw_body
    )
    headers["Content-Type"] = "application/json"
    try:
        response = await request.app.state.upstream_client.post(
            f"{settings.operation_service_url}{upstream_path}",
            content=raw_body,
            headers=headers,
            timeout=httpx.Timeout(15.0, connect=2.0, pool=2.0),
        )
    except httpx.TimeoutException:
        return JSONResponse(
            status_code=503, content={"accepted": False, "error": "upstream_timeout"}
        )
    except httpx.RequestError as exc:
        logger.warning("FedEx webhook forward failed error_type=%s", type(exc).__name__)
        return JSONResponse(
            status_code=503, content={"accepted": False, "error": "upstream_unavailable"}
        )
    return Response(
        content=response.content,
        status_code=response.status_code,
        media_type=response.headers.get("content-type"),
    )


@app.api_route("/api/v1/{service}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
@app.api_route("/api/v1/{service}/", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def proxy_service_root(
    service: str,
    request: Request,
    user: dict = Depends(get_current_user),
):
    return await _proxy_to_service(service, "", request, user)


@app.api_route("/api/v1/{service}/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def proxy_request(
    service: str,
    path: str,
    request: Request,
    user: dict = Depends(get_current_user),
):
    return await _proxy_to_service(service, path, request, user)


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "version": "0.1.0",
        "docs": "/docs",
        "services": list(SERVICE_MAP.keys()),
    }
