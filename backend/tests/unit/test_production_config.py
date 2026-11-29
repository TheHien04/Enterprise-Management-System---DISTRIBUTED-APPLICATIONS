import pytest
from pydantic import ValidationError

from backend.gateway.app.core.config import Settings


def _valid_production_settings(**overrides) -> Settings:
    values = {
        "ENV": "production",
        "debug": False,
        "demo_mode": False,
        "auth_mode": "oidc",
        "jwt_secret": "a-random-production-only-secret-with-48-bytes",
        "oidc_issuer_url": "https://identity.example.com/realms/logistics",
        "oidc_audience": "udpt-api",
        "oidc_client_id": "udpt-portal",
        "oidc_roles_claim": "realm_access.roles",
        "oidc_user_id_claim": "sub",
        "oidc_role_map_json": '{"logistics-operator":"OPERATIONS"}',
        "redis_url": "rediss://:a-long-redis-password@redis.example.com:6380/0",
        "cors_origins": "https://portal.example.com",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_production_profile_accepts_hardened_oidc_and_tls_settings():
    settings = _valid_production_settings()

    assert settings.environment == "production"
    assert settings.auth_mode == "oidc"
    assert not settings.demo_mode


def test_production_profile_rejects_demo_auth_and_sample_secrets():
    with pytest.raises(ValidationError, match="Unsafe production configuration") as error:
        _valid_production_settings(
            auth_mode="demo",
            demo_mode=True,
            jwt_secret="local-only-change-before-sharing-or-deploying",
            cors_origins="http://localhost:5173",
            redis_url="redis://redis:6379/0",
        )

    message = str(error.value)
    assert "AUTH_MODE must be oidc" in message
    assert "JWT_SECRET must not contain a sample/demo value" in message
    assert "CORS_ORIGINS must contain HTTPS origins only" in message
    assert "REDIS_URL must use rediss:// with authentication" in message


def test_non_production_demo_configuration_remains_available():
    settings = Settings(
        _env_file=None,
        environment="development",
        demo_mode=True,
        auth_mode="demo",
        jwt_secret="a-local-development-secret-with-more-than-32-bytes",
    )

    assert settings.demo_mode
    assert settings.auth_mode == "demo"
