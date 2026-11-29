"""OIDC discovery, JWKS caching, and access-token validation for the gateway."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any
from urllib.parse import urlsplit

import httpx
import jwt
from fastapi import HTTPException
from jwt.exceptions import InvalidTokenError

from .config import settings

logger = logging.getLogger(__name__)
JWKS_CACHE_SECONDS = 300
UNKNOWN_KID_REFRESH_COOLDOWN_SECONDS = 30
DISCOVERY_CACHE_SECONDS = 900
HTTP_TIMEOUT_SECONDS = 4.0


class OIDCProviderUnavailable(Exception):
    """The configured identity provider could not be reached or has invalid metadata."""


def _check_url(url: str, *, allow_http: bool) -> None:
    parsed = urlsplit(url)
    local_hosts = {"localhost", "127.0.0.1", "::1", "host.docker.internal", "keycloak"}
    allowed_schemes = {"https"}
    if allow_http and parsed.hostname in local_hosts:
        allowed_schemes.add("http")
    if (
        parsed.scheme not in allowed_schemes
        or not parsed.netloc
        or parsed.username
        or parsed.password
    ):
        raise OIDCProviderUnavailable("The identity provider returned an unsafe endpoint URL")


def _claim_at_path(claims: dict[str, Any], path: str) -> Any:
    value: Any = claims
    for segment in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(segment)
    return value


def _map_roles(claims: dict[str, Any]) -> list[str]:
    provider_roles = _claim_at_path(claims, settings.oidc_roles_claim)
    if isinstance(provider_roles, str):
        provider_roles = [provider_roles]
    if not isinstance(provider_roles, list) or any(
        not isinstance(role, str) for role in provider_roles
    ):
        return []

    role_map = json.loads(settings.oidc_role_map_json)
    mapped = {role_map[role] for role in provider_roles if role in role_map}
    return sorted(mapped)


class OIDCVerifier:
    """Validates RS256 access tokens against issuer discovery and cached JWKS."""

    def __init__(self) -> None:
        self._metadata: dict[str, Any] | None = None
        self._metadata_expires = 0.0
        self._jwks: dict[str, Any] | None = None
        self._jwks_expires = 0.0
        self._jwks_fetched_at = 0.0
        self._unknown_kid_refresh_after = 0.0
        self._lock = asyncio.Lock()

    async def _fetch_json(self, url: str) -> dict[str, Any]:
        _check_url(url, allow_http=settings.oidc_allow_insecure_http)
        try:
            async with httpx.AsyncClient(
                timeout=HTTP_TIMEOUT_SECONDS,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = await client.get(url, headers={"Accept": "application/json"})
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OIDCProviderUnavailable(
                "The identity provider is temporarily unavailable"
            ) from exc
        if not isinstance(data, dict):
            raise OIDCProviderUnavailable("The identity provider returned invalid metadata")
        return data

    async def _get_metadata(self, *, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        if not force and self._metadata and now < self._metadata_expires:
            return self._metadata
        async with self._lock:
            now = time.monotonic()
            if not force and self._metadata and now < self._metadata_expires:
                return self._metadata
            discovery_url = (
                f"{settings.oidc_issuer_url.rstrip('/')}/.well-known/openid-configuration"
            )
            metadata = await self._fetch_json(discovery_url)
            if metadata.get("issuer") != settings.oidc_issuer_url:
                raise OIDCProviderUnavailable(
                    "OIDC discovery issuer does not match OIDC_ISSUER_URL"
                )
            jwks_uri = metadata.get("jwks_uri")
            if not isinstance(jwks_uri, str):
                raise OIDCProviderUnavailable("OIDC discovery document has no jwks_uri")
            _check_url(jwks_uri, allow_http=settings.oidc_allow_insecure_http)
            self._metadata = metadata
            self._metadata_expires = now + DISCOVERY_CACHE_SECONDS
            return metadata

    async def _get_jwks(self, *, force: bool = False) -> dict[str, Any]:
        metadata = await self._get_metadata()
        now = time.monotonic()
        if not force and self._jwks and now < self._jwks_expires:
            return self._jwks
        async with self._lock:
            now = time.monotonic()
            if not force and self._jwks and now < self._jwks_expires:
                return self._jwks
            jwks = await self._fetch_json(metadata["jwks_uri"])
            if not isinstance(jwks.get("keys"), list):
                raise OIDCProviderUnavailable("The identity provider returned invalid signing keys")
            self._jwks = jwks
            self._jwks_expires = now + JWKS_CACHE_SECONDS
            self._jwks_fetched_at = now
            return jwks

    async def _refresh_jwks_for_unknown_kid(self) -> dict[str, Any]:
        """Refresh once for a newly rotated key, with a global cooldown for random kids."""
        async with self._lock:
            now = time.monotonic()
            if self._jwks and now - self._jwks_fetched_at < UNKNOWN_KID_REFRESH_COOLDOWN_SECONDS:
                return self._jwks
            if now < self._unknown_kid_refresh_after:
                if self._jwks:
                    return self._jwks
                raise OIDCProviderUnavailable("OIDC signing keys are not cached")

            # Set the cooldown before I/O so concurrent unknown-kid requests cannot fan out.
            self._unknown_kid_refresh_after = now + UNKNOWN_KID_REFRESH_COOLDOWN_SECONDS
            metadata = self._metadata
            if not metadata or not isinstance(metadata.get("jwks_uri"), str):
                raise OIDCProviderUnavailable("OIDC discovery metadata is not cached")
            jwks = await self._fetch_json(metadata["jwks_uri"])
            if not isinstance(jwks.get("keys"), list):
                raise OIDCProviderUnavailable("The identity provider returned invalid signing keys")
            self._jwks = jwks
            self._jwks_expires = now + JWKS_CACHE_SECONDS
            self._jwks_fetched_at = now
            return jwks

    @staticmethod
    def _matching_signing_key(jwks: dict[str, Any], kid: str) -> dict[str, Any] | None:
        for key in jwks["keys"]:
            if (
                isinstance(key, dict)
                and key.get("kid") == kid
                and key.get("kty") == "RSA"
                and key.get("use", "sig") == "sig"
                and key.get("alg", "RS256") == "RS256"
            ):
                return key
        return None

    async def _key_for_kid(self, kid: str) -> dict[str, Any]:
        jwks = await self._get_jwks()
        key = self._matching_signing_key(jwks, kid)
        if key:
            return key

        jwks = await self._refresh_jwks_for_unknown_kid()
        key = self._matching_signing_key(jwks, kid)
        if key:
            return key
        raise InvalidTokenError("No trusted signing key matches the token")

    async def verify(self, token: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
                raise InvalidTokenError("Only kid-bound RS256 tokens are accepted")
            jwk = await self._key_for_kid(header["kid"])
            key = jwt.PyJWK.from_dict(jwk, algorithm="RS256").key
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=settings.oidc_audience,
                issuer=settings.oidc_issuer_url,
                options={
                    "require": ["exp", "iat", "iss", "aud", "sub"],
                },
            )
        except OIDCProviderUnavailable:
            raise
        except (jwt.PyJWTError, TypeError, ValueError) as exc:
            raise InvalidTokenError("Invalid or expired OIDC access token") from exc

        roles = _map_roles(claims)
        if not roles:
            raise PermissionError("Authenticated identity has no mapped UDPT role")
        user_id = _claim_at_path(claims, settings.oidc_user_id_claim)
        if not isinstance(user_id, str) or not user_id.strip():
            raise InvalidTokenError("OIDC access token has no configured user identifier claim")
        username = claims.get("preferred_username") or claims.get("email") or user_id
        return {
            "sub": user_id,
            "oidc_sub": claims["sub"],
            "username": str(username),
            "name": str(claims.get("name") or username),
            "roles": roles,
            "exp": claims["exp"],
            "iat": claims["iat"],
            "iss": claims["iss"],
            "aud": claims["aud"],
        }


oidc_verifier = OIDCVerifier()


async def authenticate_oidc_access_token(token: str) -> dict[str, Any]:
    try:
        return await oidc_verifier.verify(token)
    except OIDCProviderUnavailable as exc:
        logger.warning("OIDC verification unavailable: %s", type(exc).__name__)
        raise HTTPException(
            status_code=503, detail="Identity provider is temporarily unavailable"
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=403, detail="Authenticated identity has no application role"
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token") from exc
