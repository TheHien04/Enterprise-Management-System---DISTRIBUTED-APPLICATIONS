import asyncio
import base64
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.exceptions import InvalidTokenError

from backend.gateway.app.core import oidc


def _b64url_integer(value: int) -> str:
    width = (value.bit_length() + 7) // 8
    return base64.urlsafe_b64encode(value.to_bytes(width, "big")).rstrip(b"=").decode("ascii")


def _new_signing_key():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "kid": "udpt-unit-key",
        "use": "sig",
        "alg": "RS256",
        "n": _b64url_integer(public_numbers.n),
        "e": _b64url_integer(public_numbers.e),
    }
    return private_pem, jwk


def _claims(**overrides):
    current = int(time.time())
    return {
        "iss": "https://idp.example.test/realms/udpt",
        "aud": "udpt-api",
        "sub": "usr-42",
        "preferred_username": "operator42",
        "name": "Operations User",
        "realm_access": {"roles": ["udpt-operations", "unmapped-role"]},
        "iat": current,
        "exp": current + 300,
        **overrides,
    }


def _configure_oidc(monkeypatch):
    monkeypatch.setattr(
        oidc.settings,
        "oidc_issuer_url",
        "https://idp.example.test/realms/udpt",
    )
    monkeypatch.setattr(oidc.settings, "oidc_audience", "udpt-api")
    monkeypatch.setattr(oidc.settings, "oidc_roles_claim", "realm_access.roles")
    monkeypatch.setattr(
        oidc.settings,
        "oidc_role_map_json",
        '{"udpt-operations":"OPERATIONS"}',
    )
    monkeypatch.setattr(oidc.settings, "oidc_user_id_claim", "sub")
    monkeypatch.setattr(oidc.settings, "oidc_allow_insecure_http", False)


def _mock_provider(monkeypatch, verifier: oidc.OIDCVerifier, jwk: dict):
    async def fetch_json(url: str):
        if url.endswith("/.well-known/openid-configuration"):
            return {
                "issuer": oidc.settings.oidc_issuer_url,
                "jwks_uri": "https://idp.example.test/realms/udpt/protocol/openid-connect/certs",
            }
        return {"keys": [jwk]}

    monkeypatch.setattr(verifier, "_fetch_json", fetch_json)


@pytest.mark.asyncio
async def test_oidc_access_token_is_verified_and_roles_are_explicitly_mapped(monkeypatch):
    _configure_oidc(monkeypatch)
    private_pem, jwk = _new_signing_key()
    verifier = oidc.OIDCVerifier()
    _mock_provider(monkeypatch, verifier, jwk)
    token = jwt.encode(_claims(), private_pem, algorithm="RS256", headers={"kid": jwk["kid"]})

    identity = await verifier.verify(token)

    assert identity["sub"] == "usr-42"
    assert identity["username"] == "operator42"
    assert identity["roles"] == ["OPERATIONS"]


@pytest.mark.asyncio
async def test_oidc_access_token_rejects_wrong_audience_and_signature(monkeypatch):
    _configure_oidc(monkeypatch)
    private_pem, jwk = _new_signing_key()
    wrong_private_pem, _ = _new_signing_key()
    verifier = oidc.OIDCVerifier()
    _mock_provider(monkeypatch, verifier, jwk)

    wrong_audience = jwt.encode(
        _claims(aud="another-api"), private_pem, algorithm="RS256", headers={"kid": jwk["kid"]}
    )
    with pytest.raises(InvalidTokenError):
        await verifier.verify(wrong_audience)

    bad_signature = jwt.encode(
        _claims(), wrong_private_pem, algorithm="RS256", headers={"kid": jwk["kid"]}
    )
    with pytest.raises(InvalidTokenError):
        await verifier.verify(bad_signature)


@pytest.mark.asyncio
async def test_oidc_access_token_rejects_unapproved_algorithm_and_unmapped_identity(monkeypatch):
    _configure_oidc(monkeypatch)
    private_pem, jwk = _new_signing_key()
    verifier = oidc.OIDCVerifier()
    _mock_provider(monkeypatch, verifier, jwk)

    hmac_token = jwt.encode(
        _claims(),
        "test-secret-with-at-least-32-bytes-long",
        algorithm="HS256",
        headers={"kid": jwk["kid"]},
    )
    with pytest.raises(InvalidTokenError):
        await verifier.verify(hmac_token)

    unmapped_token = jwt.encode(
        _claims(realm_access={"roles": ["not-mapped"]}),
        private_pem,
        algorithm="RS256",
        headers={"kid": jwk["kid"]},
    )
    with pytest.raises(PermissionError):
        await verifier.verify(unmapped_token)


@pytest.mark.asyncio
async def test_oidc_access_token_rejects_missing_required_claims(monkeypatch):
    _configure_oidc(monkeypatch)
    private_pem, jwk = _new_signing_key()
    verifier = oidc.OIDCVerifier()
    _mock_provider(monkeypatch, verifier, jwk)
    claims_without_expiry = _claims()
    claims_without_expiry.pop("exp")
    token = jwt.encode(
        claims_without_expiry,
        private_pem,
        algorithm="RS256",
        headers={"kid": jwk["kid"]},
    )

    with pytest.raises(InvalidTokenError):
        await verifier.verify(token)


@pytest.mark.asyncio
async def test_oidc_access_token_rejects_malformed_jwks_key(monkeypatch):
    _configure_oidc(monkeypatch)
    private_pem, jwk = _new_signing_key()
    malformed_jwk = {**jwk, "n": "%%%"}
    verifier = oidc.OIDCVerifier()
    _mock_provider(monkeypatch, verifier, malformed_jwk)
    token = jwt.encode(_claims(), private_pem, algorithm="RS256", headers={"kid": jwk["kid"]})

    with pytest.raises(InvalidTokenError):
        await verifier.verify(token)


@pytest.mark.asyncio
async def test_unknown_kids_share_one_cooldown_limited_jwks_refresh(monkeypatch):
    _configure_oidc(monkeypatch)
    private_pem, jwk = _new_signing_key()
    verifier = oidc.OIDCVerifier()
    fetches = {"jwks": 0}

    async def fetch_json(url: str):
        if url.endswith("/.well-known/openid-configuration"):
            return {
                "issuer": oidc.settings.oidc_issuer_url,
                "jwks_uri": "https://idp.example.test/realms/udpt/protocol/openid-connect/certs",
            }
        fetches["jwks"] += 1
        return {"keys": [jwk]}

    monkeypatch.setattr(verifier, "_fetch_json", fetch_json)
    await verifier._get_jwks()
    verifier._jwks_fetched_at = time.monotonic() - oidc.UNKNOWN_KID_REFRESH_COOLDOWN_SECONDS - 1

    tokens = [
        jwt.encode(
            _claims(),
            private_pem,
            algorithm="RS256",
            headers={"kid": f"attacker-controlled-{index}"},
        )
        for index in range(20)
    ]
    results = await asyncio.gather(
        *(verifier.verify(token) for token in tokens), return_exceptions=True
    )

    assert all(isinstance(result, InvalidTokenError) for result in results)
    assert fetches["jwks"] == 2  # one initial fetch and one shared unknown-kid refresh
