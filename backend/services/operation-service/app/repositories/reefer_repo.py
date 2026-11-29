from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import ReeferDevice, ReeferReading


class ReeferRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_device(self, device_id: UUID, *, lock: bool = False) -> ReeferDevice | None:
        if not lock:
            return await self.session.get(ReeferDevice, device_id)
        result = await self.session.scalars(
            select(ReeferDevice).where(ReeferDevice.id == device_id).with_for_update()
        )
        return result.first()

    async def get_device_by_reference(self, device_reference: str) -> ReeferDevice | None:
        result = await self.session.scalars(
            select(ReeferDevice).where(ReeferDevice.device_reference == device_reference)
        )
        return result.first()

    async def get_reading(self, device_id: UUID, source_event_id: str) -> ReeferReading | None:
        result = await self.session.scalars(
            select(ReeferReading).where(
                ReeferReading.device_id == device_id,
                ReeferReading.source_event_id == source_event_id,
            )
        )
        return result.first()

    async def list_readings(self, shipment_id: UUID, *, limit: int = 100) -> list[ReeferReading]:
        result = await self.session.scalars(
            select(ReeferReading)
            .where(ReeferReading.shipment_id == shipment_id)
            .order_by(ReeferReading.observed_at.desc(), ReeferReading.id.desc())
            .limit(limit)
        )
        return list(result)

    async def list_devices_for_shipment(self, shipment_id: UUID) -> list[ReeferDevice]:
        result = await self.session.scalars(
            select(ReeferDevice).where(ReeferDevice.shipment_id == shipment_id)
        )
        return list(result)

    async def add_reading(self, reading: ReeferReading) -> ReeferReading:
        self.session.add(reading)
        await self.session.flush()
        return reading
