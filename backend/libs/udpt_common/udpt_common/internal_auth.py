"""Short-lived, request-bound HMAC assertions for trusted service traffic."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Any

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

from udpt_common.request_context import get_request_id

ASSERTION_TTL_SECONDS = 60


class _UserAssertionSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    demo_mode: bool = False
    gateway_assertion_key: str | None = None
    gateway_assertion_key_audit_service: str | None = None
    gateway_assertion_key_billing_service: str | None = None
    gateway_assertion_key_contract_service: str | None = None
    gateway_assertion_key_esign_service: str | None = None
    gateway_assertion_key_notification_service: str | None = None
    gateway_assertion_key_operation_service: str | None = None
    gateway_assertion_key_pricing_service: str | None = None
    gateway_assertion_key_workflow_service: str | None = None


class _InternalAssertionSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    demo_mode: bool = False
    internal_auth_secret: str | None = None
    internal_auth_key_audit_service: str | None = None
    internal_auth_key_billing_service: str | None = None
    internal_auth_key_contract_service: str | None = None
    internal_auth_key_api_gateway: str | None = None
    internal_auth_key_esign_service: str | None = None
    internal_auth_key_notification_service: str | None = None
    internal_auth_key_operation_service: str | None = None
    internal_auth_key_pricing_service: str | None = None
    internal_auth_key_workflow_service: str | None = None


def _internal_secret(variable: str) -> str | None:
    settings = _InternalAssertionSettings()
    secret = getattr(settings, variable.lower(), None)
    if not secret and settings.demo_mode:
        secret = settings.internal_auth_secret
    if secret and len(secret) < 32:
        raise RuntimeError(f"{variable} must contain at least 32 characters")
    return secret


def _signature(
    message: str,
    *,
    internal: bool = False,
    service_name: str | None = None,
) -> str:
    if internal:
        variable = "INTERNAL_AUTH_SECRET"
        if service_name:
            variable = "INTERNAL_AUTH_KEY_" + service_name.upper().replace("-", "_")
        secret = _internal_secret(variable)
        if not secret:
            raise RuntimeError(f"{variable} must be configured for service authentication")
    else:
        settings = _UserAssertionSettings()
        variable = "gateway_assertion_key"
        if service_name:
            variable += "_" + service_name.replace("-", "_")
        secret = getattr(settings, variable, None)
        if not secret and settings.demo_mode:
            secret = settings.gateway_assertion_key
        if not secret:
            raise RuntimeError(f"{variable.upper()} must be configured for gateway assertions")
        if len(secret) < 32:
            raise RuntimeError(f"{variable.upper()} must contain at least 32 characters")
    key = secret.encode()
    return hmac.new(key, message.encode(), hashlib.sha256).hexdigest()


def _request_message(
    kind: str,
    timestamp: str,
    nonce: str,
    identity: str,
    method: str,
    path: str,
    body: bytes = b"",
) -> str:
    if not method or not path or not path.startswith("/"):
        raise ValueError("Both HTTP method and absolute request path are required")
    body_digest = hashlib.sha256(body).hexdigest()
    return f"{kind}\n{timestamp}\n{nonce}\n{identity}\n{method.upper()}\n{path}\n{body_digest}"


def _pack_signature(nonce: str, digest: str) -> str:
    return f"{nonce}.{digest}"


def assertion_nonce(signature: str | None) -> str | None:
    """Extract the nonce embedded in a signed assertion, rejecting malformed values."""
    if not signature:
        return None
    nonce, separator, digest = signature.partition(".")
    if (
        not separator
        or not nonce
        or len(digest) != 64
        or any(c not in "0123456789abcdef" for c in digest)
    ):
        return None
    return nonce


def _unpack_signature(signature: str | None) -> tuple[str, str] | None:
    nonce = assertion_nonce(signature)
    if nonce is None or signature is None:
        return None
    return nonce, signature.partition(".")[2]


def _is_fresh(timestamp: str, now: int | None = None) -> bool:
    try:
        return abs((now or int(time.time())) - int(timestamp)) <= ASSERTION_TTL_SECONDS
    except ValueError:
        return False


def sign_user_assertion(
    user_id: str,
    roles: str,
    timestamp: str | None = None,
    *,
    method: str,
    path: str,
    target_service: str | None = None,
    body: bytes = b"",
) -> tuple[str, str]:
    timestamp = timestamp or str(int(time.time()))
    nonce = secrets.token_urlsafe(18)
    identity = f"{user_id}\n{roles}"
    digest = _signature(
        _request_message("user", timestamp, nonce, identity, method, path, body),
        service_name=target_service,
    )
    return timestamp, _pack_signature(nonce, digest)


def verify_user_assertion(
    user_id: str,
    roles: str,
    timestamp: str | None,
    signature: str | None,
    *,
    method: str,
    path: str,
    target_service: str | None = None,
    body: bytes = b"",
) -> bool:
    if not timestamp or not _is_fresh(timestamp):
        return False
    packed = _unpack_signature(signature)
    if not packed:
        return False
    nonce, digest = packed
    try:
        identity = f"{user_id}\n{roles}"
        expected = _signature(
            _request_message("user", timestamp, nonce, identity, method, path, body),
            service_name=target_service,
        )
    except (RuntimeError, ValueError):
        return False
    return hmac.compare_digest(expected, digest)


def signed_internal_headers(
    service_name: str,
    *,
    method: str,
    path: str,
    query_params: dict[str, str] | list[tuple[str, str]] | None = None,
    json_body: Any | None = None,
    raw_body: bytes | None = None,
) -> dict[str, str]:
    timestamp = str(int(time.time()))
    nonce = secrets.token_urlsafe(18)
    query = str(httpx.QueryParams(query_params))
    request_target = f"{path}?{query}" if query else path
    if raw_body is not None and json_body is not None:
        raise ValueError("Provide either raw_body or json_body, not both")
    body = (
        raw_body
        if raw_body is not None
        else (
            httpx.Request("POST", "http://udpt.invalid", json=json_body).content
            if json_body is not None
            else b""
        )
    )
    message = _request_message(
        "service", timestamp, nonce, service_name, method, request_target, body
    )
    signature = _pack_signature(nonce, _signature(message, internal=True, service_name=None))
    headers = {
        "X-Internal-Service": service_name,
        "X-Internal-Timestamp": timestamp,
        "X-Internal-Signature": signature,
    }
    request_id = get_request_id()
    if request_id:
        headers["X-Request-ID"] = request_id
    return headers


def verify_internal_service(
    service_name: str | None,
    timestamp: str | None,
    signature: str | None,
    *,
    method: str,
    path: str,
    body: bytes = b"",
) -> bool:
    if not service_name or not timestamp or not _is_fresh(timestamp):
        return False
    packed = _unpack_signature(signature)
    if not packed:
        return False
    nonce, digest = packed
    try:
        message = _request_message("service", timestamp, nonce, service_name, method, path, body)
        expected = _signature(message, internal=True, service_name=service_name)
    except (RuntimeError, ValueError):
        return False
    return hmac.compare_digest(expected, digest)
