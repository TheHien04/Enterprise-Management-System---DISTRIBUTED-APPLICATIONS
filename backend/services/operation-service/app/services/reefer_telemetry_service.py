from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.audit_helper import log_audit
from udpt_common.exceptions import ConflictError, NotFoundError, ValidationError

from app.core.config import settings
from app.models.entities import ReeferDevice, ReeferReading
from app.repositories.reefer_repo import ReeferRepository
from app.repositories.shipment_repo import ShipmentRepository
from app.schemas.shipment import (
    ReeferDeviceCreate,
    ReeferDeviceOut,
    ReeferDeviceProvisionedOut,
    ReeferReadingCreate,
    ReeferReadingOut,
    ShipmentEventCreate,
)
from app.services.shipment_service import ShipmentService


class ReeferTelemetryService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = ReeferRepository(session)
        self.shipments = ShipmentRepository(session)

    async def provision_device(
        self, shipment_id: UUID, payload: ReeferDeviceCreate, *, actor_id: str
    ) -> ReeferDeviceProvisionedOut:
        if not await self.shipments.get_by_id(shipment_id):
            raise NotFoundError("Shipment not found")
        if await self.repo.get_device_by_reference(payload.device_reference):
            raise ConflictError("Reefer device reference already exists")
        token = secrets.token_urlsafe(40)
        device = ReeferDevice(
            id=uuid4(),
            shipment_id=shipment_id,
            device_reference=payload.device_reference,
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            minimum_temperature_c=payload.minimum_temperature_c,
            maximum_temperature_c=payload.maximum_temperature_c,
            active=True,
            created_by=actor_id,
        )
        try:
            async with self.session.begin_nested():
                self.session.add(device)
                await self.session.flush()
        except IntegrityError as exc:
            raise ConflictError("Reefer device reference already exists") from exc
        await log_audit(
            service_name="operation-service",
            entity_type="REEFER_DEVICE",
            entity_id=str(device.id),
            action="CREATE",
            actor_id=actor_id,
            after_state={
                "shipment_id": str(shipment_id),
                "device_reference": device.device_reference,
                "minimum_temperature_c": float(device.minimum_temperature_c),
                "maximum_temperature_c": float(device.maximum_temperature_c),
            },
            audit_service_url=settings.audit_service_url,
        )
        return ReeferDeviceProvisionedOut(
            device=ReeferDeviceOut.model_validate(device),
            token=token,
            webhook_path=f"/api/v1/webhooks/reefer-devices/{device.id}/readings",
        )

    async def list_readings(self, shipment_id: UUID, *, limit: int = 100) -> list[ReeferReadingOut]:
        if not await self.shipments.get_by_id(shipment_id):
            raise NotFoundError("Shipment not found")
        devices = await self.repo.list_devices_for_shipment(shipment_id)
        device_by_id = {device.id: device for device in devices}
        return [
            self._reading_out(item, device_by_id[item.device_id])
            for item in await self.repo.list_readings(shipment_id, limit=limit)
        ]

    async def list_devices(self, shipment_id: UUID) -> list[ReeferDeviceOut]:
        if not await self.shipments.get_by_id(shipment_id):
            raise NotFoundError("Shipment not found")
        devices = await self.repo.list_devices_for_shipment(shipment_id)
        return [ReeferDeviceOut.model_validate(device) for device in devices]

    async def rotate_device_token(
        self, shipment_id: UUID, device_id: UUID, *, actor_id: str
    ) -> ReeferDeviceProvisionedOut:
        device = await self.repo.get_device(device_id, lock=True)
        if not device or device.shipment_id != shipment_id:
            raise NotFoundError("Reefer device not found")
        token = secrets.token_urlsafe(40)
        device.token_hash = hashlib.sha256(token.encode()).hexdigest()
        device.active = True
        await self.session.flush()
        await log_audit(
            service_name="operation-service",
            entity_type="REEFER_DEVICE",
            entity_id=str(device.id),
            action="ROTATE_CREDENTIAL",
            actor_id=actor_id,
            after_state={
                "shipment_id": str(shipment_id),
                "device_reference": device.device_reference,
            },
            audit_service_url=settings.audit_service_url,
        )
        return ReeferDeviceProvisionedOut(
            device=ReeferDeviceOut.model_validate(device),
            token=token,
            webhook_path=f"/api/v1/webhooks/reefer-devices/{device.id}/readings",
        )

    async def revoke_device(
        self, shipment_id: UUID, device_id: UUID, *, actor_id: str
    ) -> ReeferDeviceOut:
        device = await self.repo.get_device(device_id, lock=True)
        if not device or device.shipment_id != shipment_id:
            raise NotFoundError("Reefer device not found")
        if device.active:
            device.active = False
            await self.session.flush()
            await log_audit(
                service_name="operation-service",
                entity_type="REEFER_DEVICE",
                entity_id=str(device.id),
                action="REVOKE_CREDENTIAL",
                actor_id=actor_id,
                after_state={
                    "shipment_id": str(shipment_id),
                    "device_reference": device.device_reference,
                },
                audit_service_url=settings.audit_service_url,
            )
        return ReeferDeviceOut.model_validate(device)

    async def record_reading(
        self,
        device_id: UUID,
        payload: ReeferReadingCreate,
        *,
        token: str | None,
    ) -> ReeferReadingOut:
        device = await self.repo.get_device(device_id, lock=True)
        if not device or not device.active or not token:
            raise NotFoundError("Device not found")
        supplied_hash = hashlib.sha256(token.encode()).hexdigest()
        if not hmac.compare_digest(supplied_hash, device.token_hash):
            raise NotFoundError("Device not found")

        now = datetime.now(UTC)
        observed_at = payload.observed_at.astimezone(UTC)
        if observed_at > now + timedelta(minutes=10) or observed_at < now - timedelta(days=30):
            raise ValidationError(
                "Sensor timestamp must be within the last 30 days and not over 10 minutes ahead"
            )

        existing = await self.repo.get_reading(device.id, payload.source_event_id)
        if existing:
            if self._same_reading(existing, payload):
                return self._reading_out(existing, device)
            raise ConflictError("Sensor event ID was already used with different telemetry")

        reading = ReeferReading(
            id=uuid4(),
            shipment_id=device.shipment_id,
            device_id=device.id,
            source_event_id=payload.source_event_id,
            temperature_c=payload.temperature_c,
            humidity_pct=payload.humidity_pct,
            observed_at=observed_at,
        )
        try:
            async with self.session.begin_nested():
                await self.repo.add_reading(reading)
        except IntegrityError as exc:
            existing = await self.repo.get_reading(device.id, payload.source_event_id)
            if existing and self._same_reading(existing, payload):
                return self._reading_out(existing, device)
            raise ConflictError("Sensor event ID has already been recorded") from exc

        device.last_seen_at = now
        outside_range = payload.temperature_c < float(
            device.minimum_temperature_c
        ) or payload.temperature_c > float(device.maximum_temperature_c)
        if outside_range:
            shipment_service = ShipmentService(self.session)
            await shipment_service.add_event(
                device.shipment_id,
                ShipmentEventCreate(
                    event_type="EQUIPMENT",
                    event_classifier_code="ACT",
                    event_code="TEMP",
                    milestone="EXCEPTION",
                    event_datetime=observed_at,
                    description=(
                        f"Reefer temperature {payload.temperature_c:.2f} C is outside the "
                        f"configured {float(device.minimum_temperature_c):.2f} to "
                        f"{float(device.maximum_temperature_c):.2f} C range."
                    ),
                    provider_event_id=f"iot-{hashlib.sha256(f'{device.id}:{payload.source_event_id}'.encode()).hexdigest()}",
                ),
                actor_id=device.created_by,
                source_provider="IOT",
            )
        return self._reading_out(reading, device)

    @staticmethod
    def _reading_out(reading: ReeferReading, device: ReeferDevice) -> ReeferReadingOut:
        temperature = float(reading.temperature_c)
        minimum = float(device.minimum_temperature_c)
        maximum = float(device.maximum_temperature_c)
        return ReeferReadingOut(
            id=reading.id,
            shipment_id=reading.shipment_id,
            device_id=reading.device_id,
            source_event_id=reading.source_event_id,
            temperature_c=temperature,
            humidity_pct=float(reading.humidity_pct) if reading.humidity_pct is not None else None,
            observed_at=reading.observed_at,
            received_at=reading.received_at,
            minimum_temperature_c=minimum,
            maximum_temperature_c=maximum,
            within_range=minimum <= temperature <= maximum,
        )

    @staticmethod
    def _same_reading(existing: ReeferReading, payload: ReeferReadingCreate) -> bool:
        return (
            float(existing.temperature_c) == payload.temperature_c
            and (float(existing.humidity_pct) if existing.humidity_pct is not None else None)
            == payload.humidity_pct
            and existing.observed_at == payload.observed_at.astimezone(UTC)
        )
