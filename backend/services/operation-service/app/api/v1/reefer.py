from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.deps import RequestUser, get_request_user
from udpt_common.exceptions import ForbiddenError
from udpt_common.responses import SuccessResponse

from app.core.deps import get_db
from app.schemas.shipment import (
    ReeferDeviceCreate,
    ReeferDeviceOut,
    ReeferDeviceProvisionedOut,
    ReeferReadingCreate,
    ReeferReadingOut,
)
from app.services.reefer_telemetry_service import ReeferTelemetryService

router = APIRouter(tags=["Reefer telemetry"])


@router.get(
    "/shipments/{shipment_id}/reefer-devices",
    response_model=SuccessResponse[list[ReeferDeviceOut]],
)
async def list_reefer_devices(
    shipment_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not any(user.has_role(role) for role in ("OPERATIONS", "DIRECTOR", "ADMIN")):
        raise ForbiddenError("Shipment devices are not available to this role")
    data = await ReeferTelemetryService(session).list_devices(shipment_id)
    return SuccessResponse(data=data)


@router.post(
    "/shipments/{shipment_id}/reefer-devices",
    response_model=SuccessResponse[ReeferDeviceProvisionedOut],
)
async def provision_reefer_device(
    shipment_id: UUID,
    payload: ReeferDeviceCreate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("ADMIN"):
        raise ForbiddenError("Only an administrator can provision sensor credentials")
    data = await ReeferTelemetryService(session).provision_device(
        shipment_id, payload, actor_id=user.user_id
    )
    return SuccessResponse(data=data, message="Sensor credential created; the token is shown once")


@router.post(
    "/shipments/{shipment_id}/reefer-devices/{device_id}/rotate",
    response_model=SuccessResponse[ReeferDeviceProvisionedOut],
)
async def rotate_reefer_device_token(
    shipment_id: UUID,
    device_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("ADMIN"):
        raise ForbiddenError("Only an administrator can rotate sensor credentials")
    data = await ReeferTelemetryService(session).rotate_device_token(
        shipment_id, device_id, actor_id=user.user_id
    )
    return SuccessResponse(
        data=data, message="Sensor credential rotated; the new token is shown once"
    )


@router.post(
    "/shipments/{shipment_id}/reefer-devices/{device_id}/revoke",
    response_model=SuccessResponse[ReeferDeviceOut],
)
async def revoke_reefer_device_token(
    shipment_id: UUID,
    device_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("ADMIN"):
        raise ForbiddenError("Only an administrator can revoke sensor credentials")
    data = await ReeferTelemetryService(session).revoke_device(
        shipment_id, device_id, actor_id=user.user_id
    )
    return SuccessResponse(data=data, message="Sensor credential revoked")


@router.get(
    "/shipments/{shipment_id}/reefer-readings",
    response_model=SuccessResponse[list[ReeferReadingOut]],
)
async def list_reefer_readings(
    shipment_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not any(user.has_role(role) for role in ("OPERATIONS", "DIRECTOR", "ADMIN")):
        raise ForbiddenError("Shipment telemetry is not available to this role")
    data = await ReeferTelemetryService(session).list_readings(shipment_id, limit=limit)
    return SuccessResponse(data=data)


@router.post(
    "/webhooks/reefer-devices/{device_id}/readings",
    response_model=SuccessResponse[ReeferReadingOut],
)
async def ingest_reefer_reading(
    device_id: UUID,
    payload: ReeferReadingCreate,
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db),
):
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    data = await ReeferTelemetryService(session).record_reading(device_id, payload, token=token)
    return SuccessResponse(data=data, message="Reefer reading recorded")
