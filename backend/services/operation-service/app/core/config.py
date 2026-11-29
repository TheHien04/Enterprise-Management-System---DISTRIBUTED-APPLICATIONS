from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "operation-service"
    service_title: str = "Operations and Shipment Visibility Service"
    service_description: str = (
        "Shipment visibility, carrier tracking, reefer telemetry, and billing periods"
    )
    service_port: int = 8003
    debug: bool = False

    database_url: str
    redis_url: str = "redis://redis:6379/0"
    kafka_bootstrap_servers: str = "kafka:9092"
    jwt_algorithm: str = "HS256"
    audit_service_url: str = "http://audit-service:8007"
    logistics_locations_file: str = "/data/logistics_locations.csv"
    fedex_api_key: str = ""
    fedex_secret_key: str = ""
    fedex_environment: Literal["sandbox", "production"] = "sandbox"
    weather_forecast_enabled: bool = True

    @property
    def fedex_tracking_enabled(self) -> bool:
        return bool(self.fedex_api_key.strip() and self.fedex_secret_key.strip())


settings = Settings()
