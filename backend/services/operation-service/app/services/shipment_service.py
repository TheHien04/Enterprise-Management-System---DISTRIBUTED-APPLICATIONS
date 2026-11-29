from datetime import UTC, datetime
from functools import lru_cache
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.audit_helper import log_audit
from udpt_common.exceptions import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationError,
)
from udpt_common.outbox import enqueue_domain_event

from app.core.config import settings
from app.db.base import OutboxEvent
from app.domain.shipment_projection import compute_shipment_projection
from app.integrations.fedex_tracking import FedExTrackingClient, FedExTrackingError
from app.integrations.fedex_webhook import map_fedex_aiv_webhook
from app.integrations.weather_forecast import (
    OpenMeteoForecastClient,
    WeatherForecastError,
)
from app.models.entities import Shipment, ShipmentEvent
from app.repositories.operation_repo import LocationRepository
from app.repositories.shipment_repo import ShipmentRepository
from app.schemas.shipment import (
    CustomerShipmentDetailOut,
    CustomerShipmentEventOut,
    CustomerShipmentOut,
    ShipmentCreate,
    ShipmentDetailOut,
    ShipmentEventCreate,
    ShipmentEventOut,
    ShipmentOut,
    ShipmentWeatherRiskOut,
)


def shipment_out(
    shipment: Shipment, events: list[ShipmentEvent], *, now: datetime | None = None
) -> ShipmentOut:
    return ShipmentOut(
        id=shipment.id,
        shipment_reference=shipment.shipment_reference,
        carrier_name=shipment.carrier_name,
        tracking_reference=shipment.tracking_reference,
        customer_reference=shipment.customer_reference,
        origin_location_code=shipment.origin_location_code,
        destination_location_code=shipment.destination_location_code,
        planned_departure_at=shipment.planned_departure_at,
        planned_arrival_at=shipment.planned_arrival_at,
        priority=shipment.priority,
        created_by=shipment.created_by,
        created_at=shipment.created_at,
        **compute_shipment_projection(shipment, events, now=now),
    )


def _same_event(existing: ShipmentEvent, shipment_id: UUID, payload: ShipmentEventCreate) -> bool:
    return (
        existing.shipment_id == shipment_id
        and existing.event_type == payload.event_type
        and existing.event_classifier_code == payload.event_classifier_code
        and existing.event_code == payload.event_code
        and existing.milestone == payload.milestone
        and existing.event_datetime == payload.event_datetime
        and existing.event_location_code == payload.event_location_code
        and existing.description == payload.description
    )


class ShipmentService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = ShipmentRepository(session)
        self.location_repo = LocationRepository(session)

    async def list_shipments(
        self,
        *,
        query: str | None = None,
        limit: int = 100,
        offset: int = 0,
        customer_user_id: str | None = None,
    ) -> list[ShipmentOut]:
        shipments = await self.repo.list_all(
            query=query, limit=limit, offset=offset, customer_user_id=customer_user_id
        )
        event_rows = await self.repo.list_events_for_shipments(
            [shipment.id for shipment in shipments]
        )
        events_by_shipment: dict[UUID, list[ShipmentEvent]] = {
            shipment.id: [] for shipment in shipments
        }
        for event in event_rows:
            events_by_shipment[event.shipment_id].append(event)
        return [shipment_out(shipment, events_by_shipment[shipment.id]) for shipment in shipments]

    async def list_customer_shipments(self, customer_user_id: str) -> list[CustomerShipmentOut]:
        shipments = await self.repo.list_all(
            query=None, limit=200, offset=0, customer_user_id=customer_user_id
        )
        event_rows = await self.repo.list_events_for_shipments(
            [shipment.id for shipment in shipments]
        )
        events_by_shipment: dict[UUID, list[ShipmentEvent]] = {
            shipment.id: [] for shipment in shipments
        }
        for event in event_rows:
            events_by_shipment[event.shipment_id].append(event)
        return [
            self._customer_shipment_out(shipment, events_by_shipment[shipment.id])
            for shipment in shipments
        ]

    async def get_customer_shipment(
        self, shipment_id: UUID, customer_user_id: str
    ) -> CustomerShipmentDetailOut:
        shipment = await self.repo.get_customer_shipment(shipment_id, customer_user_id)
        if not shipment:
            raise NotFoundError("Shipment not found")
        events = await self.repo.list_events(shipment.id)
        return CustomerShipmentDetailOut(
            shipment=self._customer_shipment_out(shipment, events),
            events=[
                CustomerShipmentEventOut(
                    id=event.id,
                    event_type=event.event_type,
                    event_classifier_code=event.event_classifier_code,
                    event_code=event.event_code,
                    milestone=event.milestone,
                    event_datetime=event.event_datetime,
                    event_location_code=event.event_location_code,
                    description=self._public_event_description(event),
                )
                for event in events
                if event.event_classifier_code == "ACT"
            ],
        )

    @staticmethod
    def _public_event_description(event: ShipmentEvent) -> str:
        return {
            "BOOKED": "Shipment booking recorded",
            "PICKED_UP": "Shipment picked up",
            "DEPARTED": "Shipment departed a location",
            "ARRIVED": "Shipment arrived at a location",
            "DELIVERED": "Shipment delivered",
            "EXCEPTION": "Shipment needs attention",
            "CUSTOMS_HOLD": "Shipment is awaiting customs clearance",
            "CANCELLED": "Shipment cancelled",
        }.get(event.milestone, "Shipment event recorded")

    @staticmethod
    def _customer_shipment_out(
        shipment: Shipment, events: list[ShipmentEvent]
    ) -> CustomerShipmentOut:
        projection = compute_shipment_projection(shipment, events)
        return CustomerShipmentOut(
            id=shipment.id,
            shipment_reference=shipment.shipment_reference,
            carrier_name=shipment.carrier_name,
            tracking_reference=shipment.tracking_reference,
            origin_location_code=shipment.origin_location_code,
            destination_location_code=shipment.destination_location_code,
            planned_departure_at=shipment.planned_departure_at,
            planned_arrival_at=shipment.planned_arrival_at,
            priority=shipment.priority,
            status=projection["status"],
            risk_level=projection["risk_level"],
            risk_reason=projection["risk_reason"],
            estimated_arrival_at=projection["estimated_arrival_at"],
            estimated_arrival_source=projection["estimated_arrival_source"],
            last_event_at=projection["last_event_at"],
            event_count=sum(event.event_classifier_code == "ACT" for event in events),
        )

    async def get_shipment(self, shipment_id: UUID) -> ShipmentDetailOut:
        shipment = await self.repo.get_by_id(shipment_id)
        if not shipment:
            raise NotFoundError("Shipment not found")
        events = await self.repo.list_events(shipment.id)
        return ShipmentDetailOut(
            shipment=shipment_out(shipment, events),
            events=[ShipmentEventOut.model_validate(event) for event in events],
        )

    async def create_shipment(self, payload: ShipmentCreate, *, actor_id: str) -> ShipmentOut:
        if await self.repo.get_by_reference(payload.shipment_reference):
            raise ConflictError("Shipment reference already exists")

        locations = await self.location_repo.get_many(
            [payload.origin_location_code, payload.destination_location_code]
        )
        missing = sorted(
            {payload.origin_location_code, payload.destination_location_code} - set(locations)
        )
        if missing:
            raise ValidationError(f"Unknown UN/LOCODE location: {', '.join(missing)}")
        unapproved = sorted(
            code
            for code, location in locations.items()
            if location.status not in LocationRepository.APPROVED_STATUSES
        )
        if unapproved:
            raise ValidationError(
                f"Location is not approved for operations: {', '.join(unapproved)}"
            )

        shipment = Shipment(
            id=uuid4(),
            **payload.model_dump(),
            created_by=actor_id,
        )
        try:
            async with self.session.begin_nested():
                await self.repo.add_shipment(shipment)
        except IntegrityError as exc:
            raise ConflictError("Shipment reference already exists") from exc

        await log_audit(
            service_name="operation-service",
            entity_type="SHIPMENT",
            entity_id=str(shipment.id),
            action="CREATE",
            actor_id=actor_id,
            after_state={
                "shipment_reference": shipment.shipment_reference,
                "tracking_reference": shipment.tracking_reference,
                "origin_location_code": shipment.origin_location_code,
                "destination_location_code": shipment.destination_location_code,
                "planned_arrival_at": shipment.planned_arrival_at.isoformat(),
            },
            audit_service_url=settings.audit_service_url,
        )
        await enqueue_domain_event(
            self.session,
            OutboxEvent,
            "SHIPMENT_CREATED",
            {
                "event_version": 1,
                "shipment_id": str(shipment.id),
                "shipment_reference": shipment.shipment_reference,
                "actor_id": actor_id,
            },
        )
        return shipment_out(shipment, [])

    async def add_event(
        self,
        shipment_id: UUID,
        payload: ShipmentEventCreate,
        *,
        actor_id: str,
        source_provider: str = "MANUAL",
    ) -> ShipmentEventOut:
        shipment = await self.repo.get_by_id(shipment_id)
        if not shipment:
            raise NotFoundError("Shipment not found")

        if payload.event_location_code:
            location = await self.location_repo.get_many([payload.event_location_code])
            if payload.event_location_code not in location:
                raise ValidationError(f"Unknown UN/LOCODE location: {payload.event_location_code}")
            if (
                location[payload.event_location_code].status
                not in LocationRepository.APPROVED_STATUSES
            ):
                raise ValidationError(
                    f"Location is not approved for operations: {payload.event_location_code}"
                )

        if payload.provider_event_id:
            existing = await self.repo.get_event_by_provider_id(
                source_provider, payload.provider_event_id
            )
            if existing:
                if _same_event(existing, shipment_id, payload):
                    return ShipmentEventOut.model_validate(existing)
                raise ConflictError(
                    "Provider event ID was already recorded with different event data"
                )

        event = ShipmentEvent(
            id=uuid4(),
            shipment_id=shipment.id,
            event_type=payload.event_type,
            event_classifier_code=payload.event_classifier_code,
            event_code=payload.event_code,
            milestone=payload.milestone,
            event_datetime=payload.event_datetime,
            event_location_code=payload.event_location_code,
            description=payload.description,
            source_provider=source_provider,
            provider_event_id=payload.provider_event_id,
            created_by=actor_id,
        )
        try:
            async with self.session.begin_nested():
                await self.repo.add_event(event)
        except IntegrityError as exc:
            if payload.provider_event_id:
                existing = await self.repo.get_event_by_provider_id(
                    source_provider, payload.provider_event_id
                )
                if existing and _same_event(existing, shipment_id, payload):
                    return ShipmentEventOut.model_validate(existing)
            raise ConflictError("Provider event ID has already been recorded") from exc

        event_payload = {
            "event_version": 1,
            "shipment_id": str(shipment.id),
            "shipment_reference": shipment.shipment_reference,
            "event_id": str(event.id),
            "event_type": event.event_type,
            "event_classifier_code": event.event_classifier_code,
            "event_code": event.event_code,
            "milestone": event.milestone,
            "event_datetime": event.event_datetime.isoformat(),
            "event_location_code": event.event_location_code,
            "source_provider": event.source_provider,
            "description": event.description,
            "actor_id": actor_id,
            "customer_user_id": shipment.customer_user_id,
        }
        await log_audit(
            service_name="operation-service",
            entity_type="SHIPMENT_EVENT",
            entity_id=str(event.id),
            action="CREATE",
            actor_id=actor_id,
            after_state=event_payload,
            audit_service_url=settings.audit_service_url,
        )
        await enqueue_domain_event(
            self.session,
            OutboxEvent,
            "SHIPMENT_EVENT_RECORDED",
            event_payload,
        )
        return ShipmentEventOut.model_validate(event)

    async def update_customer_access(
        self,
        shipment_id: UUID,
        *,
        customer_user_id: str | None,
        verification_note: str,
        actor_id: str,
    ) -> ShipmentOut:
        shipment = await self.repo.get_by_id(shipment_id)
        if not shipment:
            raise NotFoundError("Shipment not found")
        previous_user_id = shipment.customer_user_id
        shipment.customer_user_id = customer_user_id
        await self.session.flush()
        await log_audit(
            service_name="operation-service",
            entity_type="SHIPMENT_CUSTOMER_ACCESS",
            entity_id=str(shipment.id),
            action="UPDATE",
            actor_id=actor_id,
            before_state={"customer_user_id": previous_user_id},
            after_state={
                "customer_user_id": customer_user_id,
                "verification_note": verification_note,
                "verified_by": actor_id,
            },
            audit_service_url=settings.audit_service_url,
        )
        events = await self.repo.list_events(shipment.id)
        return shipment_out(shipment, events)

    async def get_customer_access(self, shipment_id: UUID) -> str | None:
        shipment = await self.repo.get_by_id(shipment_id)
        if not shipment:
            raise NotFoundError("Shipment not found")
        return shipment.customer_user_id

    async def sync_fedex(self, shipment_id: UUID, *, actor_id: str) -> dict:
        shipment = await self.repo.get_by_id(shipment_id)
        if not shipment:
            raise NotFoundError("Shipment not found")
        if "FEDEX" not in shipment.carrier_name.upper():
            raise ValidationError(
                "The configured live connector supports FedEx tracking numbers only"
            )
        if not settings.fedex_tracking_enabled:
            raise ServiceUnavailableError("FedEx API credentials are not configured on the server")
        try:
            snapshot = await _fedex_client().track(shipment.tracking_reference)
        except FedExTrackingError as exc:
            raise ServiceUnavailableError(str(exc)) from exc

        added = 0
        for provider_event in snapshot.events:
            existing = (
                await self.repo.get_event_by_provider_id("FEDEX", provider_event.provider_event_id)
                if provider_event.provider_event_id
                else None
            )
            await self.add_event(
                shipment_id,
                provider_event,
                actor_id=actor_id,
                source_provider="FEDEX",
            )
            if existing is None:
                added += 1
        return {
            "provider": "FEDEX",
            "events_received": len(snapshot.events),
            "events_added": added,
            "estimated_arrival_at": snapshot.estimated_arrival_at,
            "synced_at": datetime.now(UTC),
        }

    async def ingest_fedex_aiv_webhook(self, payload: dict) -> dict:
        if not isinstance(payload.get("trackResult"), dict):
            # FedEx may send setup/authentication messages to the callback URL.
            return {"matched": False, "ignored_control_message": True, "processed_events": 0}
        snapshot = map_fedex_aiv_webhook(payload)
        shipment = await self.repo.get_fedex_by_tracking_reference(snapshot.tracking_number)
        if shipment is None:
            return {"matched": False, "processed_events": 0}

        for event in snapshot.events:
            await self.add_event(
                shipment.id,
                event,
                actor_id="fedex-aiv",
                source_provider="FEDEX",
            )
        return {"matched": True, "processed_events": len(snapshot.events)}

    async def get_destination_weather_risk(self, shipment_id: UUID) -> ShipmentWeatherRiskOut:
        if not settings.weather_forecast_enabled:
            raise ServiceUnavailableError("Destination weather context is disabled")
        shipment = await self.repo.get_by_id(shipment_id)
        if not shipment:
            raise NotFoundError("Shipment not found")
        destination = await self.location_repo.get_many([shipment.destination_location_code])
        location = destination.get(shipment.destination_location_code)
        if location is None or location.latitude is None or location.longitude is None:
            raise ValidationError("Destination has no coordinates for a weather forecast")
        events = await self.repo.list_events(shipment.id)
        projection = compute_shipment_projection(shipment, events)
        target_at = projection["estimated_arrival_at"] or shipment.planned_arrival_at
        target_source = "CARRIER_ETA" if projection["estimated_arrival_at"] else "PLANNED_ARRIVAL"
        try:
            snapshot = await _weather_client().assess_destination(
                latitude=location.latitude,
                longitude=location.longitude,
                target_at=target_at,
                target_source=target_source,
            )
        except WeatherForecastError as exc:
            raise ServiceUnavailableError(str(exc)) from exc
        return ShipmentWeatherRiskOut.model_validate(snapshot.__dict__)


@lru_cache(maxsize=1)
def _fedex_client() -> FedExTrackingClient:
    return FedExTrackingClient(
        settings.fedex_api_key,
        settings.fedex_secret_key,
        environment=settings.fedex_environment,
    )


@lru_cache(maxsize=1)
def _weather_client() -> OpenMeteoForecastClient:
    return OpenMeteoForecastClient()
