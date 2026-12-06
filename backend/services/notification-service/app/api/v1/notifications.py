from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.deps import RequestUser, get_request_user
from udpt_common.exceptions import ForbiddenError
from udpt_common.internal_auth import verify_internal_service
from udpt_common.responses import SuccessResponse

from app.core.deps import get_db
from app.repositories.notification_repo import NotificationRepository
from app.schemas.notification import (
    NotificationCreate,
    NotificationOut,
    NotificationPreferences,
    NotificationPreferencesUpdate,
)
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _service(session: AsyncSession) -> NotificationService:
    return NotificationService(NotificationRepository(session))


@router.get("", response_model=SuccessResponse[list[NotificationOut]])
async def list_notifications(
    user_id: str | None = Query(None),
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if user_id and user_id != user.user_id:
        raise ForbiddenError("Notifications can only be read by their owner")
    data = await _service(session).list_by_user(user.user_id)
    return SuccessResponse(data=data)


@router.get("/preferences", response_model=SuccessResponse[NotificationPreferences])
async def get_notification_preferences(
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("CUSTOMER"):
        raise ForbiddenError("Customer notification preferences are not available to this role")
    data = await _service(session).get_preferences(user.user_id)
    return SuccessResponse(data=data)


@router.patch("/preferences", response_model=SuccessResponse[NotificationPreferences])
async def update_notification_preferences(
    payload: NotificationPreferencesUpdate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("CUSTOMER"):
        raise ForbiddenError("Customer notification preferences are not available to this role")
    data = await _service(session).set_shipment_updates_preference(
        user.user_id, payload.customer_shipment_updates_enabled
    )
    return SuccessResponse(data=data, message="Notification preferences updated")


@router.post("", response_model=SuccessResponse[NotificationOut])
async def create_notification(
    request: Request,
    payload: NotificationCreate,
    session: AsyncSession = Depends(get_db),
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
):
    if x_internal_service != "contract-service" or not verify_internal_service(
        x_internal_service,
        x_internal_timestamp,
        x_internal_signature,
        method=request.method,
        path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
        body=await request.body(),
    ):
        raise ForbiddenError("Internal endpoint only")
    data = await _service(session).create(payload)
    return SuccessResponse(data=data, message="Notification created")


@router.patch("/{notification_id}/read", response_model=SuccessResponse[NotificationOut])
async def mark_notification_read(
    notification_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    data = await _service(session).mark_read(notification_id, user.user_id)
    return SuccessResponse(data=data, message="Notification marked as read")
