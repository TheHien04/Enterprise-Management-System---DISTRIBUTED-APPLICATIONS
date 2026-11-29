from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Shipment, ShipmentEvent


class ShipmentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_all(
        self, *, query: str | None, limit: int, offset: int, customer_user_id: str | None = None
    ) -> list[Shipment]:
        stmt = select(Shipment).order_by(Shipment.created_at.desc(), Shipment.id)
        if customer_user_id is not None:
            stmt = stmt.where(Shipment.customer_user_id == customer_user_id)
        if query:
            term = f"%{query.strip()}%"
            stmt = stmt.where(
                Shipment.shipment_reference.ilike(term)
                | Shipment.carrier_name.ilike(term)
                | Shipment.tracking_reference.ilike(term)
                | Shipment.customer_reference.ilike(term)
                | Shipment.origin_location_code.ilike(term)
                | Shipment.destination_location_code.ilike(term)
            )
        result = await self.session.scalars(stmt.limit(limit).offset(offset))
        return list(result)

    async def get_by_id(self, shipment_id: UUID) -> Shipment | None:
        return await self.session.get(Shipment, shipment_id)

    async def get_customer_shipment(
        self, shipment_id: UUID, customer_user_id: str
    ) -> Shipment | None:
        result = await self.session.scalars(
            select(Shipment).where(
                Shipment.id == shipment_id,
                Shipment.customer_user_id == customer_user_id,
            )
        )
        return result.first()

    async def get_by_reference(self, shipment_reference: str) -> Shipment | None:
        result = await self.session.scalars(
            select(Shipment).where(Shipment.shipment_reference == shipment_reference)
        )
        return result.first()

    async def get_fedex_by_tracking_reference(self, tracking_reference: str) -> Shipment | None:
        result = await self.session.scalars(
            select(Shipment)
            .where(
                Shipment.tracking_reference == tracking_reference,
                func.lower(Shipment.carrier_name).like("%fedex%"),
            )
            .limit(2)
        )
        matches = list(result)
        # Ambiguous tracking references must not update an arbitrary shipment.
        return matches[0] if len(matches) == 1 else None

    async def add_shipment(self, shipment: Shipment) -> Shipment:
        self.session.add(shipment)
        await self.session.flush()
        return shipment

    async def list_events(self, shipment_id: UUID) -> list[ShipmentEvent]:
        result = await self.session.scalars(
            select(ShipmentEvent)
            .where(ShipmentEvent.shipment_id == shipment_id)
            .order_by(ShipmentEvent.event_datetime.desc(), ShipmentEvent.created_at.desc())
        )
        return list(result)

    async def list_events_for_shipments(self, shipment_ids: list[UUID]) -> list[ShipmentEvent]:
        if not shipment_ids:
            return []
        result = await self.session.scalars(
            select(ShipmentEvent)
            .where(ShipmentEvent.shipment_id.in_(shipment_ids))
            .order_by(ShipmentEvent.event_datetime.desc(), ShipmentEvent.created_at.desc())
        )
        return list(result)

    async def get_event_by_provider_id(
        self, source_provider: str, provider_event_id: str
    ) -> ShipmentEvent | None:
        result = await self.session.scalars(
            select(ShipmentEvent).where(
                ShipmentEvent.source_provider == source_provider,
                ShipmentEvent.provider_event_id == provider_event_id,
            )
        )
        return result.first()

    async def add_event(self, event: ShipmentEvent) -> ShipmentEvent:
        self.session.add(event)
        await self.session.flush()
        return event
