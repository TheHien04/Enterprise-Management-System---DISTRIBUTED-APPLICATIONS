from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ShipmentPriority = Literal["STANDARD", "HIGH", "CRITICAL"]
ShipmentStatus = Literal["PLANNED", "IN_TRANSIT", "DELIVERED", "EXCEPTION", "CANCELLED"]
ShipmentRisk = Literal["ON_TRACK", "WATCH", "LATE", "EXCEPTION", "DELIVERED"]
EventType = Literal["SHIPMENT", "TRANSPORT", "EQUIPMENT"]
EventClassifier = Literal["ACT", "PLN", "EST"]
ShipmentMilestone = Literal[
    "BOOKED",
    "PICKED_UP",
    "DEPARTED",
    "ARRIVED",
    "DELIVERED",
    "EXCEPTION",
    "CUSTOMS_HOLD",
    "CANCELLED",
    "OTHER",
]


def _require_timezone(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must include a timezone offset")
    return value


class ShipmentCreate(BaseModel):
    shipment_reference: str = Field(min_length=2, max_length=64)
    carrier_name: str = Field(min_length=2, max_length=100)
    tracking_reference: str = Field(min_length=2, max_length=100)
    customer_reference: str | None = Field(default=None, max_length=100)
    origin_location_code: str = Field(
        min_length=5, max_length=5, pattern=r"^[A-Za-z]{2}[A-Za-z0-9]{3}$"
    )
    destination_location_code: str = Field(
        min_length=5, max_length=5, pattern=r"^[A-Za-z]{2}[A-Za-z0-9]{3}$"
    )
    planned_departure_at: datetime
    planned_arrival_at: datetime
    priority: ShipmentPriority = "STANDARD"

    @field_validator("shipment_reference", "carrier_name", "tracking_reference")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value

    @field_validator("customer_reference")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("origin_location_code", "destination_location_code")
    @classmethod
    def normalize_location_code(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("planned_departure_at", "planned_arrival_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        return _require_timezone(value)

    @field_validator("shipment_reference")
    @classmethod
    def normalize_reference_case(cls, value: str) -> str:
        return value.upper()

    @model_validator(mode="after")
    def validate_route_and_schedule(self):
        if self.origin_location_code == self.destination_location_code:
            raise ValueError("Origin and destination must be different")
        if self.planned_arrival_at <= self.planned_departure_at:
            raise ValueError("Planned arrival must be later than planned departure")
        return self


class ShipmentEventCreate(BaseModel):
    event_type: EventType
    event_classifier_code: EventClassifier = "ACT"
    event_code: str = Field(min_length=4, max_length=4, pattern=r"^[A-Za-z0-9]{4}$")
    milestone: ShipmentMilestone = "OTHER"
    event_datetime: datetime
    event_location_code: str | None = Field(
        default=None, min_length=5, max_length=5, pattern=r"^[A-Za-z]{2}[A-Za-z0-9]{3}$"
    )
    description: str = Field(min_length=2, max_length=500)
    provider_event_id: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("event_code")
    @classmethod
    def normalize_event_code(cls, value: str) -> str:
        return value.upper()

    @field_validator("event_location_code")
    @classmethod
    def normalize_event_location(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None

    @field_validator("event_datetime")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        return _require_timezone(value)

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Description cannot be blank")
        return value

    @field_validator("provider_event_id")
    @classmethod
    def normalize_provider_event_id(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class ShipmentEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    shipment_id: UUID
    event_type: EventType
    event_classifier_code: EventClassifier
    event_code: str
    milestone: ShipmentMilestone
    event_datetime: datetime
    event_location_code: str | None
    description: str
    source_provider: str
    provider_event_id: str | None
    created_by: str
    created_at: datetime


class ShipmentOut(BaseModel):
    id: UUID
    shipment_reference: str
    carrier_name: str
    tracking_reference: str
    customer_reference: str | None
    origin_location_code: str
    destination_location_code: str
    planned_departure_at: datetime
    planned_arrival_at: datetime
    priority: ShipmentPriority
    status: ShipmentStatus
    risk_level: ShipmentRisk
    risk_reason: str
    estimated_arrival_at: datetime | None
    estimated_arrival_source: str | None = None
    last_event_at: datetime | None
    last_event_code: str | None
    event_count: int
    created_by: str
    created_at: datetime


class ShipmentDetailOut(BaseModel):
    shipment: ShipmentOut
    events: list[ShipmentEventOut]


class CarrierSyncOut(BaseModel):
    provider: Literal["FEDEX"]
    events_received: int
    events_added: int
    estimated_arrival_at: datetime | None
    synced_at: datetime


class CarrierIntegrationStatus(BaseModel):
    fedex_enabled: bool
    fedex_environment: Literal["sandbox", "production"]
    synchronization_mode: Literal["operator-triggered"] = "operator-triggered"


class ShipmentWeatherRiskOut(BaseModel):
    provider: Literal["OPEN_METEO"]
    forecast_target_at: datetime
    target_source: Literal["CARRIER_ETA", "PLANNED_ARRIVAL"]
    sampled_at: datetime | None
    weather_code: int | None
    precipitation_probability_pct: float | None
    precipitation_mm: float | None
    wind_speed_kmh: float | None
    wind_gusts_kmh: float | None
    risk_level: Literal["LOW", "ELEVATED", "SEVERE", "UNKNOWN"]
    risk_reasons: list[str]
    scope_note: str


class CustomerShipmentEventOut(BaseModel):
    id: UUID
    event_type: EventType
    event_classifier_code: EventClassifier
    event_code: str
    milestone: ShipmentMilestone
    event_datetime: datetime
    event_location_code: str | None
    description: str


class CustomerShipmentOut(BaseModel):
    id: UUID
    shipment_reference: str
    carrier_name: str
    tracking_reference: str
    origin_location_code: str
    destination_location_code: str
    planned_departure_at: datetime
    planned_arrival_at: datetime
    priority: ShipmentPriority
    status: ShipmentStatus
    risk_level: ShipmentRisk
    risk_reason: str
    estimated_arrival_at: datetime | None
    estimated_arrival_source: str | None = None
    last_event_at: datetime | None
    event_count: int


class CustomerShipmentDetailOut(BaseModel):
    shipment: CustomerShipmentOut
    events: list[CustomerShipmentEventOut]


class CustomerAccessUpdate(BaseModel):
    customer_user_id: str | None = Field(default=None, min_length=1, max_length=128)
    verification_note: str = Field(min_length=4, max_length=300)

    @field_validator("customer_user_id")
    @classmethod
    def normalize_customer_user_id(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("verification_note")
    @classmethod
    def normalize_verification_note(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Record the out-of-band identity verification reference")
        return value


class CustomerAccessOut(BaseModel):
    customer_user_id: str | None


class ReeferDeviceCreate(BaseModel):
    device_reference: str = Field(min_length=2, max_length=64)
    minimum_temperature_c: float = Field(ge=-80, le=79.99)
    maximum_temperature_c: float = Field(ge=-79.99, le=80)

    @field_validator("device_reference")
    @classmethod
    def normalize_device_reference(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Device reference cannot be blank")
        return value

    @model_validator(mode="after")
    def validate_temperature_range(self):
        if self.minimum_temperature_c >= self.maximum_temperature_c:
            raise ValueError("Minimum temperature must be lower than maximum temperature")
        return self


class ReeferDeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    shipment_id: UUID
    device_reference: str
    minimum_temperature_c: float
    maximum_temperature_c: float
    active: bool
    created_at: datetime
    last_seen_at: datetime | None


class ReeferDeviceProvisionedOut(BaseModel):
    device: ReeferDeviceOut
    token: str
    webhook_path: str
    token_displayed_once: bool = True


class ReeferReadingCreate(BaseModel):
    source_event_id: str = Field(min_length=1, max_length=128)
    temperature_c: float = Field(ge=-80, le=80)
    humidity_pct: float | None = Field(default=None, ge=0, le=100)
    observed_at: datetime

    @field_validator("source_event_id")
    @classmethod
    def normalize_source_event_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Sensor event ID cannot be blank")
        return value

    @field_validator("observed_at")
    @classmethod
    def require_observed_timezone(cls, value: datetime) -> datetime:
        return _require_timezone(value)


class ReeferReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    shipment_id: UUID
    device_id: UUID
    source_event_id: str
    temperature_c: float
    humidity_pct: float | None
    observed_at: datetime
    received_at: datetime
    minimum_temperature_c: float = 0
    maximum_temperature_c: float = 0
    within_range: bool = True
