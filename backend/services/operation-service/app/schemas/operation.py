from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class PeriodCreate(BaseModel):
    period: str = Field(pattern=r"^\d{4}-\d{2}$")

    @field_validator("period")
    @classmethod
    def validate_month(cls, value: str) -> str:
        month = int(value[5:7])
        if not 1 <= month <= 12:
            raise ValueError("Billing period month must be between 01 and 12")
        return value


class PeriodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    period: str
    status: str


class VolumeCreate(BaseModel):
    contract_code: str = Field(min_length=1, max_length=32)
    service_code: str = Field(min_length=1, max_length=32)
    quantity: float = Field(gt=0, allow_inf_nan=False)
    record_date: date
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    location_code: str | None = Field(default=None, min_length=5, max_length=5)
    origin_location_code: str | None = Field(default=None, min_length=5, max_length=5)
    destination_location_code: str | None = Field(default=None, min_length=5, max_length=5)

    @field_validator("period")
    @classmethod
    def validate_month(cls, value: str) -> str:
        month = int(value[5:7])
        if not 1 <= month <= 12:
            raise ValueError("Billing period month must be between 01 and 12")
        return value

    @field_validator("location_code", "origin_location_code", "destination_location_code")
    @classmethod
    def normalize_location_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else value

    @model_validator(mode="after")
    def date_must_match_period(self):
        if self.record_date.strftime("%Y-%m") != self.period:
            raise ValueError("Record date must fall within the selected billing period")
        return self


class VolumeUpdate(BaseModel):
    quantity: float = Field(gt=0, allow_inf_nan=False)


class VolumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contract_code: str
    service_code: str
    quantity: float
    record_date: date
    period: str
    location_code: str | None
    origin_location_code: str | None
    destination_location_code: str | None


class LocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    country_code: str
    country_name: str
    location_code: str
    name: str
    name_ascii: str
    subdivision: str
    functions: str
    status: str
    change_indicator: str
    updated_ym: str
    iata_code: str
    alternate_names: str
    latitude: float | None
    longitude: float | None
    source_release: str
