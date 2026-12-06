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
from app.integrations.customer_master import CustomerMasterClient
from app.integrations.fedex_tracking import FedExTrackingClient, FedExTrackingError
from app.integrations.fedex_webhook import map_fedex_aiv_webhook
from app.integrations.weather_forecast import (
    OpenMeteoForecastClient,
    WeatherForecastError,
)
from app.models.entities import (
    QuoteRequest,
    Shipment,
    ShipmentClaim,
    ShipmentDocument,
    ShipmentEvent,
)
from app.repositories.operation_repo import LocationRepository
from app.repositories.shipment_repo import ShipmentRepository
from app.schemas.shipment import (
    CustomerShipmentDetailOut,
    CustomerShipmentEventOut,
    CustomerShipmentOut,
    PublicShipmentTrackingOut,
    QuoteRequestCreate,
    QuoteRequestOut,
    QuoteRequestUpdate,
    ShipmentClaimCreate,
    ShipmentClaimOut,
    ShipmentClaimUpdate,
    ShipmentCreate,
    ShipmentDetailOut,
    ShipmentDocumentOut,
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
        transport_mode=shipment.transport_mode,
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
        self.customer_master = CustomerMasterClient()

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

    async def list_customer_shipments(
        self,
        customer_user_id: str,
        *,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CustomerShipmentOut], bool]:
        shipments = await self.repo.list_all(
            query=query, limit=limit + 1, offset=offset, customer_user_id=customer_user_id
        )
        has_more = len(shipments) > limit
        shipments = shipments[:limit]
        event_rows = await self.repo.list_events_for_shipments(
            [shipment.id for shipment in shipments]
        )
        events_by_shipment: dict[UUID, list[ShipmentEvent]] = {
            shipment.id: [] for shipment in shipments
        }
        for event in event_rows:
            events_by_shipment[event.shipment_id].append(event)
        return (
            [
                self._customer_shipment_out(shipment, events_by_shipment[shipment.id])
                for shipment in shipments
            ],
            has_more,
        )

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

    async def get_public_tracking(self, reference: str) -> PublicShipmentTrackingOut:
        shipment = await self.repo.get_public_tracking_match(reference)
        if not shipment:
            raise NotFoundError("Shipment not found")
        events = await self.repo.list_events(shipment.id)
        projection = compute_shipment_projection(shipment, events)
        latest_actual = next(
            (event for event in events if event.event_classifier_code == "ACT"), None
        )
        return PublicShipmentTrackingOut(
            shipment_reference=shipment.shipment_reference,
            tracking_reference=shipment.tracking_reference,
            carrier_name=shipment.carrier_name,
            transport_mode=shipment.transport_mode,
            origin_location_code=shipment.origin_location_code,
            destination_location_code=shipment.destination_location_code,
            planned_arrival_at=shipment.planned_arrival_at,
            estimated_arrival_at=projection["estimated_arrival_at"],
            status=projection["status"],
            risk_level=projection["risk_level"],
            last_milestone=latest_actual.milestone if latest_actual else None,
            last_event_at=latest_actual.event_datetime if latest_actual else None,
            last_event_location_code=latest_actual.event_location_code if latest_actual else None,
        )

    async def list_claims(self, *, customer_user_id: str | None = None) -> list[ShipmentClaimOut]:
        claims = await self.repo.list_claims(customer_user_id=customer_user_id)
        output = []
        for claim in claims:
            shipment = await self.repo.get_by_id(claim.shipment_id)
            if shipment:
                output.append(self._claim_out(claim, shipment.shipment_reference))
        return output

    async def create_customer_claim(
        self, shipment_id: UUID, payload: ShipmentClaimCreate, *, customer_user_id: str
    ) -> ShipmentClaimOut:
        shipment = await self.repo.get_customer_shipment(shipment_id, customer_user_id)
        if not shipment:
            raise NotFoundError("Shipment not found")
        claim = await self.repo.add_claim(
            ShipmentClaim(
                shipment_id=shipment_id,
                claim_type=payload.claim_type,
                description=payload.description,
                submitted_by=customer_user_id,
                status="OPEN",
            )
        )
        await log_audit(
            service_name="operation-service",
            entity_type="SHIPMENT_CLAIM",
            entity_id=str(claim.id),
            action="SUBMIT",
            actor_id=customer_user_id,
            after_state={"shipment_id": str(shipment_id), "claim_type": claim.claim_type},
        )
        return self._claim_out(claim, shipment.shipment_reference)

    async def update_claim(
        self, claim_id: UUID, payload: ShipmentClaimUpdate, *, actor_id: str
    ) -> ShipmentClaimOut:
        claim = await self.repo.get_claim(claim_id)
        if not claim:
            raise NotFoundError("Claim not found")
        allowed_next = {
            "OPEN": {"UNDER_REVIEW", "NEED_INFORMATION", "RESOLVED", "REJECTED"},
            "UNDER_REVIEW": {"NEED_INFORMATION", "RESOLVED", "REJECTED"},
            "NEED_INFORMATION": {"UNDER_REVIEW", "RESOLVED", "REJECTED"},
            "RESOLVED": set(),
            "REJECTED": set(),
        }
        if payload.status != claim.status and payload.status not in allowed_next[claim.status]:
            raise ValidationError(
                f"Claim cannot transition from {claim.status} to {payload.status}"
            )
        if (
            payload.status in {"NEED_INFORMATION", "RESOLVED", "REJECTED"}
            and not payload.resolution_note
        ):
            raise ValidationError("An Operations note is required for this claim status")
        before = {"status": claim.status, "resolution_note": claim.resolution_note}
        claim.status = payload.status
        claim.resolution_note = payload.resolution_note
        await self.session.flush()
        shipment = await self.repo.get_by_id(claim.shipment_id)
        await log_audit(
            service_name="operation-service",
            entity_type="SHIPMENT_CLAIM",
            entity_id=str(claim.id),
            action="UPDATE",
            actor_id=actor_id,
            before_state=before,
            after_state={"status": claim.status, "resolution_note": claim.resolution_note},
        )
        if shipment:
            status_label = claim.status.replace("_", " ").lower()
            await enqueue_domain_event(
                self.session,
                OutboxEvent,
                "SHIPMENT_CLAIM_UPDATED",
                {
                    "event_version": 1,
                    "user_id": claim.submitted_by,
                    "reference_id": str(shipment.id),
                    "shipment_reference": shipment.shipment_reference,
                    "title": f"Claim update: {shipment.shipment_reference}",
                    "body": f"Operations updated your shipment issue. Its status is now {status_label}.",
                },
            )
        return self._claim_out(claim, shipment.shipment_reference if shipment else "")

    async def list_documents(
        self, *, shipment_id: UUID | None = None, customer_user_id: str | None = None
    ) -> list[ShipmentDocumentOut]:
        documents = await self.repo.list_documents(shipment_id, customer_user_id=customer_user_id)
        output = []
        for document in documents:
            shipment = await self.repo.get_by_id(document.shipment_id)
            if shipment:
                output.append(self._document_out(document, shipment.shipment_reference))
        return output

    async def list_quote_requests(
        self, *, requester_user_id: str | None = None
    ) -> list[QuoteRequestOut]:
        return [
            self._quote_request_out(item)
            for item in await self.repo.list_quote_requests(requester_user_id=requester_user_id)
        ]

    async def create_quote_request(
        self, payload: QuoteRequestCreate, *, requester_user_id: str
    ) -> QuoteRequestOut:
        customer = await self.customer_master.resolve_portal_subject(requester_user_id)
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
                f"Location is not approved for quote requests: {', '.join(unapproved)}"
            )
        quote_request = await self.repo.add_quote_request(
            QuoteRequest(
                requester_user_id=requester_user_id,
                customer_id=customer.id,
                company_name=customer.name,
                origin_location_code=payload.origin_location_code,
                destination_location_code=payload.destination_location_code,
                transport_mode=payload.transport_mode,
                ready_date=payload.ready_date,
                cargo_description=payload.cargo_description,
                package_count=payload.package_count,
                gross_weight_kg=payload.gross_weight_kg,
                volume_cbm=payload.volume_cbm,
                dangerous_goods_status=payload.dangerous_goods_status,
                special_handling_instructions=payload.special_handling_instructions,
                status="NEW",
            )
        )
        await log_audit(
            service_name="operation-service",
            entity_type="QUOTE_REQUEST",
            entity_id=str(quote_request.id),
            action="SUBMIT",
            actor_id=requester_user_id,
            after_state={
                "origin_location_code": quote_request.origin_location_code,
                "destination_location_code": quote_request.destination_location_code,
                "transport_mode": quote_request.transport_mode,
            },
        )
        return self._quote_request_out(quote_request)

    async def update_quote_request(
        self, quote_request_id: UUID, payload: QuoteRequestUpdate, *, actor_id: str
    ) -> QuoteRequestOut:
        quote_request = await self.repo.get_quote_request_for_update(quote_request_id)
        if not quote_request:
            raise NotFoundError("Quote request not found")
        allowed_next = {
            "NEW": {"UNDER_REVIEW", "CLOSED"},
            "UNDER_REVIEW": {"RESPONDED", "CLOSED"},
            "RESPONDED": {"CLOSED"},
            "CLOSED": set(),
        }
        if (
            payload.status != quote_request.status
            and payload.status not in allowed_next[quote_request.status]
        ):
            raise ValidationError(
                f"Quote request cannot transition from {quote_request.status} to {payload.status}"
            )
        if payload.status == "RESPONDED" and not payload.response_note:
            raise ValidationError("A customer-facing response is required before responding")
        before = {"status": quote_request.status, "response_note": quote_request.response_note}
        status_changed = payload.status != quote_request.status
        quote_request.status = payload.status
        if payload.response_note is not None:
            quote_request.response_note = payload.response_note
        await self.session.flush()
        await log_audit(
            service_name="operation-service",
            entity_type="QUOTE_REQUEST",
            entity_id=str(quote_request.id),
            action="UPDATE",
            actor_id=actor_id,
            before_state=before,
            after_state={
                "status": quote_request.status,
                "response_note": quote_request.response_note,
            },
        )
        if status_changed or payload.response_note is not None:
            await enqueue_domain_event(
                self.session,
                OutboxEvent,
                "QUOTE_REQUEST_UPDATED",
                {
                    "event_version": 1,
                    "user_id": quote_request.requester_user_id,
                    "reference_id": str(quote_request.id),
                    "title": f"Quote request update: {quote_request.company_name}",
                    "body": (
                        f"Your quote request is now {quote_request.status.lower().replace('_', ' ')}. "
                        f"{quote_request.response_note or ''}"
                    ).strip(),
                },
            )
        return self._quote_request_out(quote_request)

    @staticmethod
    def _quote_request_out(quote_request: QuoteRequest) -> QuoteRequestOut:
        return QuoteRequestOut(
            id=quote_request.id,
            customer_id=quote_request.customer_id,
            company_name=quote_request.company_name,
            customer_verified=quote_request.customer_id is not None,
            origin_location_code=quote_request.origin_location_code,
            destination_location_code=quote_request.destination_location_code,
            transport_mode=quote_request.transport_mode,
            ready_date=quote_request.ready_date,
            cargo_description=quote_request.cargo_description,
            package_count=quote_request.package_count,
            gross_weight_kg=quote_request.gross_weight_kg,
            volume_cbm=quote_request.volume_cbm,
            dangerous_goods_status=quote_request.dangerous_goods_status,
            special_handling_instructions=quote_request.special_handling_instructions,
            status=quote_request.status,
            response_note=quote_request.response_note,
            created_at=quote_request.created_at,
            updated_at=quote_request.updated_at,
        )

    async def get_authorized_document(
        self, document_id: UUID, *, customer_user_id: str | None = None
    ) -> ShipmentDocument:
        document = await self.repo.get_document(document_id)
        if not document:
            raise NotFoundError("Document not found")
        if customer_user_id is not None and not await self.repo.get_customer_shipment(
            document.shipment_id, customer_user_id
        ):
            raise NotFoundError("Document not found")
        return document

    async def add_document(
        self,
        shipment_id: UUID,
        *,
        document_type: str,
        file_name: str,
        object_key: str,
        size_bytes: int,
        actor_id: str,
    ) -> ShipmentDocumentOut:
        shipment = await self.repo.get_by_id(shipment_id)
        if not shipment:
            raise NotFoundError("Shipment not found")
        document = await self.repo.add_document(
            ShipmentDocument(
                shipment_id=shipment_id,
                document_type=document_type,
                file_name=file_name,
                object_key=object_key,
                content_type="application/pdf",
                size_bytes=size_bytes,
                uploaded_by=actor_id,
            )
        )
        await log_audit(
            service_name="operation-service",
            entity_type="SHIPMENT_DOCUMENT",
            entity_id=str(document.id),
            action="UPLOAD",
            actor_id=actor_id,
            after_state={"shipment_id": str(shipment_id), "document_type": document_type},
        )
        return self._document_out(document, shipment.shipment_reference)

    @staticmethod
    def _claim_out(claim: ShipmentClaim, shipment_reference: str) -> ShipmentClaimOut:
        return ShipmentClaimOut(
            id=claim.id,
            shipment_id=claim.shipment_id,
            shipment_reference=shipment_reference,
            claim_type=claim.claim_type,
            status=claim.status,
            description=claim.description,
            resolution_note=claim.resolution_note,
            created_at=claim.created_at,
            updated_at=claim.updated_at,
        )

    @staticmethod
    def _document_out(document: ShipmentDocument, shipment_reference: str) -> ShipmentDocumentOut:
        return ShipmentDocumentOut(
            id=document.id,
            shipment_id=document.shipment_id,
            shipment_reference=shipment_reference,
            document_type=document.document_type,
            file_name=document.file_name,
            content_type="application/pdf",
            size_bytes=document.size_bytes,
            created_at=document.created_at,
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
            transport_mode=shipment.transport_mode,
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
