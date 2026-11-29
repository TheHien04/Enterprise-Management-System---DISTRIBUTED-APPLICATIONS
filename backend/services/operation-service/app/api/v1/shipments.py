import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.deps import RequestUser, get_request_user
from udpt_common.exceptions import ForbiddenError
from udpt_common.internal_auth import verify_internal_service
from udpt_common.responses import SuccessResponse

from app.core.config import settings
from app.core.deps import get_db
from app.integrations.fedex_tracking import FedExTrackingError
from app.schemas.shipment import (
    CarrierIntegrationStatus,
    CarrierSyncOut,
    CustomerAccessOut,
    CustomerAccessUpdate,
    CustomerShipmentDetailOut,
    CustomerShipmentOut,
    ShipmentCreate,
    ShipmentDetailOut,
    ShipmentEventCreate,
    ShipmentEventOut,
    ShipmentOut,
    ShipmentWeatherRiskOut,
)
from app.services.shipment_service import ShipmentService

router = APIRouter(prefix="/shipments", tags=["Shipment Visibility"])
fedex_webhook_router = APIRouter(tags=["FedEx AIV Webhook"])


@fedex_webhook_router.post("/webhooks/fedex/aiv")
async def ingest_fedex_aiv_webhook(
    request: Request,
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    if (
        not verify_internal_service(
            x_internal_service,
            x_internal_timestamp,
            x_internal_signature,
            method=request.method,
            path=request.url.path,
            body=raw_body,
        )
        or x_internal_service != "api-gateway"
    ):
        raise ForbiddenError("Authenticated API gateway required")
    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON object required")

    try:
        data = await ShipmentService(session).ingest_fedex_aiv_webhook(payload)
    except FedExTrackingError as exc:
        raise HTTPException(
            status_code=422, detail="Unsupported FedEx AIV tracking payload"
        ) from exc
    if not data["matched"]:
        # Ack unmatched references without exposing shipment data or causing retries.
        return {"accepted": True, "matched": False, "processed_events": 0}
    return {"accepted": True, **data}


@router.get("/integrations", response_model=SuccessResponse[CarrierIntegrationStatus])
async def shipment_integrations():
    return SuccessResponse(
        data=CarrierIntegrationStatus(
            fedex_enabled=settings.fedex_tracking_enabled,
            fedex_environment=settings.fedex_environment,
        )
    )


@router.get("/customer", response_model=SuccessResponse[list[CustomerShipmentOut]])
async def list_customer_shipments(
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("CUSTOMER"):
        raise ForbiddenError("Customer portal role required")
    data = await ShipmentService(session).list_customer_shipments(user.user_id)
    return SuccessResponse(data=data)


@router.get("/customer/{shipment_id}", response_model=SuccessResponse[CustomerShipmentDetailOut])
async def get_customer_shipment(
    shipment_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("CUSTOMER"):
        raise ForbiddenError("Customer portal role required")
    data = await ShipmentService(session).get_customer_shipment(shipment_id, user.user_id)
    return SuccessResponse(data=data)


@router.get("", response_model=SuccessResponse[list[ShipmentOut]])
async def list_shipments(
    q: str | None = Query(default=None, min_length=2, max_length=120),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=10_000),
    session: AsyncSession = Depends(get_db),
):
    data = await ShipmentService(session).list_shipments(query=q, limit=limit, offset=offset)
    return SuccessResponse(data=data)


@router.post("", response_model=SuccessResponse[ShipmentOut])
async def create_shipment(
    payload: ShipmentCreate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    data = await ShipmentService(session).create_shipment(payload, actor_id=user.user_id)
    return SuccessResponse(data=data, message="Shipment created")


@router.get("/{shipment_id}", response_model=SuccessResponse[ShipmentDetailOut])
async def get_shipment(
    shipment_id: UUID,
    session: AsyncSession = Depends(get_db),
):
    data = await ShipmentService(session).get_shipment(shipment_id)
    return SuccessResponse(data=data)


@router.get(
    "/{shipment_id}/weather-risk",
    response_model=SuccessResponse[ShipmentWeatherRiskOut],
)
async def get_shipment_weather_risk(
    shipment_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not any(user.has_role(role) for role in ("OPERATIONS", "DIRECTOR", "ADMIN")):
        raise ForbiddenError("Destination weather context is not available to this role")
    data = await ShipmentService(session).get_destination_weather_risk(shipment_id)
    return SuccessResponse(data=data)


@router.patch("/{shipment_id}/customer-access", response_model=SuccessResponse[ShipmentOut])
async def update_customer_access(
    shipment_id: UUID,
    payload: CustomerAccessUpdate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("ADMIN"):
        raise ForbiddenError("Only an administrator can change customer portal access")
    data = await ShipmentService(session).update_customer_access(
        shipment_id,
        customer_user_id=payload.customer_user_id,
        verification_note=payload.verification_note,
        actor_id=user.user_id,
    )
    return SuccessResponse(data=data, message="Customer shipment access updated")


@router.get("/{shipment_id}/customer-access", response_model=SuccessResponse[CustomerAccessOut])
async def get_customer_access(
    shipment_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("ADMIN"):
        raise ForbiddenError("Only an administrator can view customer portal access")
    customer_user_id = await ShipmentService(session).get_customer_access(shipment_id)
    return SuccessResponse(data=CustomerAccessOut(customer_user_id=customer_user_id))


@router.post("/{shipment_id}/sync", response_model=SuccessResponse[CarrierSyncOut])
async def sync_shipment_carrier(
    shipment_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not any(user.has_role(role) for role in ("OPERATIONS", "ADMIN")):
        raise ForbiddenError("Only Operations can request carrier synchronization")
    data = await ShipmentService(session).sync_fedex(shipment_id, actor_id=user.user_id)
    return SuccessResponse(data=data, message="Carrier tracking snapshot synchronized")


@router.post("/{shipment_id}/events", response_model=SuccessResponse[ShipmentEventOut])
async def add_shipment_event(
    shipment_id: UUID,
    payload: ShipmentEventCreate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    data = await ShipmentService(session).add_event(shipment_id, payload, actor_id=user.user_id)
    return SuccessResponse(data=data, message="Shipment event recorded")
