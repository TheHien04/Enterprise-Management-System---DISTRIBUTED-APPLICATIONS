import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BillingPeriod(Base):
    __tablename__ = "billing_periods"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    period: Mapped[str] = mapped_column(String(7), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VolumeRecord(Base):
    __tablename__ = "volume_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contract_code: Mapped[str] = mapped_column(String(32), index=True)
    service_code: Mapped[str] = mapped_column(String(32), index=True)
    quantity: Mapped[float] = mapped_column(Numeric(18, 2))
    record_date: Mapped[date] = mapped_column(Date)
    period: Mapped[str] = mapped_column(String(7), index=True)
    location_code: Mapped[str | None] = mapped_column(
        String(5), ForeignKey("logistics_locations.code"), nullable=True
    )
    origin_location_code: Mapped[str | None] = mapped_column(
        String(5), ForeignKey("logistics_locations.code"), nullable=True
    )
    destination_location_code: Mapped[str | None] = mapped_column(
        String(5), ForeignKey("logistics_locations.code"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LogisticsLocation(Base):
    __tablename__ = "logistics_locations"
    __table_args__ = (
        Index("ix_logistics_locations_country_name", "country_code", "name"),
        Index("ix_logistics_locations_status", "status"),
    )

    code: Mapped[str] = mapped_column(String(5), primary_key=True)
    country_code: Mapped[str] = mapped_column(String(2), index=True)
    country_name: Mapped[str] = mapped_column(String(100))
    location_code: Mapped[str] = mapped_column(String(3))
    name: Mapped[str] = mapped_column(String(255))
    name_ascii: Mapped[str] = mapped_column(String(255))
    subdivision: Mapped[str] = mapped_column(String(100), default="")
    functions: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(2))
    change_indicator: Mapped[str] = mapped_column(String(1), default="")
    updated_ym: Mapped[str] = mapped_column(String(4), default="")
    iata_code: Mapped[str] = mapped_column(String(3), default="")
    alternate_names: Mapped[str] = mapped_column(String(512), default="")
    coordinates_raw: Mapped[str] = mapped_column(String(16), default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_release: Mapped[str] = mapped_column(String(10))


class LogisticsDatasetVersion(Base):
    __tablename__ = "logistics_dataset_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    source_release: Mapped[str] = mapped_column(String(10))
    processed_sha256: Mapped[str] = mapped_column(String(64))
    record_count: Mapped[int] = mapped_column(Integer)
    synchronized_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Shipment(Base):
    """A customer shipment record, separate from monthly billing volume records."""

    __tablename__ = "shipments"
    __table_args__ = (
        UniqueConstraint("shipment_reference", name="uq_shipments_reference"),
        CheckConstraint(
            "priority IN ('STANDARD', 'HIGH', 'CRITICAL')", name="ck_shipments_priority"
        ),
        CheckConstraint(
            "origin_location_code <> destination_location_code", name="ck_shipments_route"
        ),
        CheckConstraint("planned_arrival_at > planned_departure_at", name="ck_shipments_schedule"),
        Index("ix_shipments_created_at", "created_at"),
        Index(
            "ix_shipments_origin_destination", "origin_location_code", "destination_location_code"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    carrier_name: Mapped[str] = mapped_column(String(100), nullable=False)
    tracking_reference: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    transport_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="NOT_SPECIFIED",
        server_default="NOT_SPECIFIED",
    )
    customer_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    customer_user_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    origin_location_code: Mapped[str] = mapped_column(
        String(5), ForeignKey("logistics_locations.code"), nullable=False
    )
    destination_location_code: Mapped[str] = mapped_column(
        String(5), ForeignKey("logistics_locations.code"), nullable=False
    )
    planned_departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    planned_arrival_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="STANDARD", nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ShipmentClaim(Base):
    __tablename__ = "shipment_claims"
    __table_args__ = (
        CheckConstraint(
            "claim_type IN ('DAMAGE', 'DELAY', 'MISSING', 'DOCUMENT', 'OTHER')",
            name="ck_shipment_claims_type",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'UNDER_REVIEW', 'NEED_INFORMATION', 'RESOLVED', 'REJECTED')",
            name="ck_shipment_claims_status",
        ),
        Index("ix_shipment_claims_shipment_created", "shipment_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False
    )
    claim_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class QuoteRequest(Base):
    __tablename__ = "quote_requests"
    __table_args__ = (
        CheckConstraint(
            "transport_mode IN ('ROAD', 'RAIL', 'SEA', 'AIR', 'MULTIMODAL')",
            name="ck_quote_requests_transport_mode",
        ),
        CheckConstraint(
            "status IN ('NEW', 'UNDER_REVIEW', 'RESPONDED', 'CLOSED')",
            name="ck_quote_requests_status",
        ),
        CheckConstraint(
            "origin_location_code <> destination_location_code",
            name="ck_quote_requests_route",
        ),
        CheckConstraint(
            "package_count IS NULL OR package_count BETWEEN 1 AND 100000",
            name="ck_quote_requests_package_count",
        ),
        CheckConstraint(
            "gross_weight_kg IS NULL OR gross_weight_kg > 0",
            name="ck_quote_requests_gross_weight",
        ),
        CheckConstraint(
            "volume_cbm IS NULL OR volume_cbm > 0",
            name="ck_quote_requests_volume",
        ),
        CheckConstraint(
            "dangerous_goods_status IN ('YES', 'NO', 'UNKNOWN')",
            name="ck_quote_requests_dangerous_goods",
        ),
        Index("ix_quote_requests_requester_created", "requester_user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    requester_user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    # Cross-service identity; intentionally stored as an opaque UUID without a cross-DB FK.
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    origin_location_code: Mapped[str] = mapped_column(
        String(5), ForeignKey("logistics_locations.code"), nullable=False
    )
    destination_location_code: Mapped[str] = mapped_column(
        String(5), ForeignKey("logistics_locations.code"), nullable=False
    )
    transport_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    ready_date: Mapped[date] = mapped_column(Date, nullable=False)
    cargo_description: Mapped[str] = mapped_column(Text, nullable=False)
    package_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gross_weight_kg: Mapped[float | None] = mapped_column(Numeric(10, 3), nullable=True)
    volume_cbm: Mapped[float | None] = mapped_column(Numeric(10, 3), nullable=True)
    dangerous_goods_status: Mapped[str] = mapped_column(
        String(8), nullable=False, default="UNKNOWN", server_default="UNKNOWN"
    )
    special_handling_instructions: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="NEW")
    response_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ShipmentDocument(Base):
    __tablename__ = "shipment_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('COMMERCIAL_INVOICE', 'PACKING_LIST', "
            "'BILL_OF_LADING', 'PROOF_OF_DELIVERY', 'OTHER')",
            name="ck_shipment_documents_type",
        ),
        CheckConstraint("content_type = 'application/pdf'", name="ck_shipment_documents_pdf"),
        CheckConstraint(
            "size_bytes BETWEEN 1 AND 10485760",
            name="ck_shipment_documents_size",
        ),
        Index("ix_shipment_documents_shipment_created", "shipment_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False
    )
    document_type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_name: Mapped[str] = mapped_column(String(140), nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False, default="application/pdf")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ShipmentEvent(Base):
    """Normalized event record; provider adapters can map into this DCSA-aligned shape."""

    __tablename__ = "shipment_events"
    __table_args__ = (
        UniqueConstraint(
            "source_provider", "provider_event_id", name="uq_shipment_event_provider_id"
        ),
        CheckConstraint(
            "event_type IN ('SHIPMENT', 'TRANSPORT', 'EQUIPMENT')", name="ck_shipment_event_type"
        ),
        CheckConstraint(
            "event_classifier_code IN ('ACT', 'PLN', 'EST')", name="ck_shipment_event_classifier"
        ),
        CheckConstraint(
            "milestone IN ('BOOKED', 'PICKED_UP', 'DEPARTED', 'ARRIVED', 'DELIVERED', "
            "'EXCEPTION', 'CUSTOMS_HOLD', 'CANCELLED', 'OTHER')",
            name="ck_shipment_event_milestone",
        ),
        Index("ix_shipment_events_shipment_time", "shipment_id", "event_datetime"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    event_classifier_code: Mapped[str] = mapped_column(String(3), nullable=False)
    event_code: Mapped[str] = mapped_column(String(4), nullable=False)
    milestone: Mapped[str] = mapped_column(String(24), nullable=False)
    event_datetime: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event_location_code: Mapped[str | None] = mapped_column(
        String(5), ForeignKey("logistics_locations.code"), nullable=True
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    source_provider: Mapped[str] = mapped_column(String(24), default="MANUAL", nullable=False)
    provider_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReeferDevice(Base):
    """Hashed bearer credential provisioned for one reefer/IoT sensor."""

    __tablename__ = "reefer_devices"
    __table_args__ = (UniqueConstraint("device_reference", name="uq_reefer_devices_reference"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    device_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    minimum_temperature_c: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    maximum_temperature_c: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReeferReading(Base):
    """Normalized temperature telemetry with per-device source-event deduplication."""

    __tablename__ = "reefer_readings"
    __table_args__ = (
        UniqueConstraint("device_id", "source_event_id", name="uq_reefer_reading_device_event"),
        CheckConstraint("temperature_c BETWEEN -80 AND 80", name="ck_reefer_reading_temperature"),
        CheckConstraint(
            "humidity_pct IS NULL OR humidity_pct BETWEEN 0 AND 100",
            name="ck_reefer_reading_humidity",
        ),
        Index("ix_reefer_readings_shipment_observed", "shipment_id", "observed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reefer_devices.id", ondelete="CASCADE"), nullable=False
    )
    source_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    temperature_c: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    humidity_pct: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
