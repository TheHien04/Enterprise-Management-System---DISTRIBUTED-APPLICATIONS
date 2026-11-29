import json
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    app_name: str = "UDPT API Gateway"
    environment: Literal["development", "test", "production"] = Field(
        default="development", validation_alias="ENV"
    )
    debug: bool = False
    demo_mode: bool = False
    auth_mode: Literal["demo", "oidc"] = "demo"
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    oidc_issuer_url: str = ""
    oidc_audience: str = ""
    oidc_client_id: str = ""
    oidc_roles_claim: str = "roles"
    oidc_role_map_json: str = "{}"
    oidc_user_id_claim: str = "sub"
    oidc_allow_insecure_http: bool = False
    fedex_webhook_security_token: str = ""
    redis_url: str = "redis://redis:6379/0"
    kafka_bootstrap_servers: str = "kafka:9092"
    rate_limit_per_minute: int = Field(default=120, ge=1, le=100_000)
    cors_origins: str = "http://localhost:5173"

    @field_validator("fedex_webhook_security_token")
    @classmethod
    def validate_fedex_webhook_token(cls, value: str) -> str:
        if value and (
            not 26 <= len(value) <= 100
            or not any(char.isupper() for char in value)
            or not any(char.islower() for char in value)
            or not any(char.isdigit() for char in value)
        ):
            raise ValueError(
                "FEDEX_WEBHOOK_SECURITY_TOKEN must be 26-100 characters and include uppercase, lowercase, and numeric characters"
            )
        return value

    contract_service_url: str = "http://contract-service:8001"
    pricing_service_url: str = "http://pricing-service:8002"
    operation_service_url: str = "http://operation-service:8003"
    billing_service_url: str = "http://billing-service:8004"
    workflow_service_url: str = "http://workflow-service:8005"
    notification_service_url: str = "http://notification-service:8006"
    audit_service_url: str = "http://audit-service:8007"
    esign_service_url: str = "http://esign-service:8008"

    @model_validator(mode="after")
    def validate_auth_configuration(self):
        if self.environment == "production":
            problems = []
            if self.debug:
                problems.append("DEBUG must be false")
            if self.demo_mode:
                problems.append("DEMO_MODE must be false")
            if self.auth_mode != "oidc":
                problems.append("AUTH_MODE must be oidc")
            if self.oidc_allow_insecure_http:
                problems.append("OIDC_ALLOW_INSECURE_HTTP must be false")
            if any(
                marker in self.jwt_secret.lower()
                for marker in ("local-only", "change-me", "example", "demo")
            ):
                problems.append("JWT_SECRET must not contain a sample/demo value")
            origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
            parsed_origins = [urlsplit(origin) for origin in origins]
            if not origins or any(
                origin.scheme != "https"
                or not origin.netloc
                or origin.path not in {"", "/"}
                or origin.query
                or origin.fragment
                or origin.username
                or origin.password
                for origin in parsed_origins
            ):
                problems.append("CORS_ORIGINS must contain HTTPS origins only")
            redis = urlsplit(self.redis_url)
            if redis.scheme != "rediss" or not redis.password:
                problems.append("REDIS_URL must use rediss:// with authentication")
            if problems:
                raise ValueError("Unsafe production configuration: " + "; ".join(problems))

        if self.auth_mode == "demo":
            if not self.demo_mode:
                raise ValueError("AUTH_MODE=demo requires DEMO_MODE=true")
            return self

        if self.demo_mode:
            raise ValueError("OIDC authentication cannot be combined with DEMO_MODE=true")
        for name, value in (
            ("OIDC_ISSUER_URL", self.oidc_issuer_url),
            ("OIDC_AUDIENCE", self.oidc_audience),
            ("OIDC_CLIENT_ID", self.oidc_client_id),
            ("OIDC_ROLES_CLAIM", self.oidc_roles_claim),
            ("OIDC_USER_ID_CLAIM", self.oidc_user_id_claim),
        ):
            if not value.strip():
                raise ValueError(f"{name} is required when AUTH_MODE=oidc")
        if not self.oidc_allow_insecure_http and not self.oidc_issuer_url.startswith("https://"):
            raise ValueError("OIDC_ISSUER_URL must use HTTPS outside local development")

        try:
            role_map = json.loads(self.oidc_role_map_json)
        except json.JSONDecodeError as exc:
            raise ValueError("OIDC_ROLE_MAP_JSON must be valid JSON") from exc
        allowed_roles = {
            "SALES_STAFF",
            "SALES_MANAGER",
            "LEGAL",
            "ACCOUNTING",
            "OPERATIONS",
            "DIRECTOR",
            "ADMIN",
            "CUSTOMER",
        }
        if not isinstance(role_map, dict) or not role_map:
            raise ValueError("OIDC_ROLE_MAP_JSON must map IdP roles to UDPT roles")
        if any(
            not isinstance(provider_role, str)
            or not provider_role.strip()
            or not isinstance(app_role, str)
            or app_role not in allowed_roles
            for provider_role, app_role in role_map.items()
        ):
            raise ValueError("OIDC_ROLE_MAP_JSON contains an invalid role mapping")
        return self


settings = Settings()
