from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NotificationCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=255)
    body: str = Field(max_length=8192)
    event_type: str | None = Field(default=None, max_length=64)
    reference_id: str | None = Field(default=None, max_length=64)
    source_event_id: str | None = Field(default=None, max_length=36)

    @field_validator("user_id", "title")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Value cannot be blank")
        return normalized


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: str
    title: str
    body: str
    read: bool
    event_type: str | None
    reference_id: str | None
    created_at: datetime


class NotificationPreferences(BaseModel):
    customer_shipment_updates_enabled: bool = True
    updated_at: datetime | None = None


class NotificationPreferencesUpdate(BaseModel):
    customer_shipment_updates_enabled: bool
