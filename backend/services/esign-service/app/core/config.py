from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "esign-service"
    service_title: str = "E-Sign Service"
    service_description: str = "Digital signing integration"
    service_port: int = 8008
    debug: bool = False
    demo_mode: bool = False
    esign_provider: str = "mock"

    database_url: str
    redis_url: str = "redis://redis:6379/0"
    kafka_bootstrap_servers: str = "kafka:9092"
    jwt_algorithm: str = "HS256"
    billing_service_url: str = "http://billing-service:8004"
    audit_service_url: str = "http://audit-service:8007"
    vnpt_econtract_base_url: str = ""
    vnpt_client_id: str = ""
    vnpt_client_secret: SecretStr = SecretStr("")
    vnpt_customer_account_id: str = ""
    vnpt_callback_key: SecretStr = SecretStr("")
    vnpt_callback_secret: SecretStr = SecretStr("")


settings = Settings()
