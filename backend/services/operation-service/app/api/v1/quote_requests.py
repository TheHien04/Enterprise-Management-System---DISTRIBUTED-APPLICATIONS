from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.deps import RequestUser, get_request_user
from udpt_common.exceptions import ForbiddenError
from udpt_common.responses import SuccessResponse

from app.core.deps import get_db
from app.schemas.shipment import QuoteRequestCreate, QuoteRequestOut, QuoteRequestUpdate
from app.services.shipment_service import ShipmentService

router = APIRouter(prefix="/quote-requests", tags=["Quote Requests"])


@router.get("", response_model=SuccessResponse[list[QuoteRequestOut]])
async def list_quote_requests(
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if user.has_role("CUSTOMER"):
        data = await ShipmentService(session).list_quote_requests(requester_user_id=user.user_id)
    elif any(user.has_role(role) for role in ("SALES_STAFF", "SALES_MANAGER", "DIRECTOR", "ADMIN")):
        data = await ShipmentService(session).list_quote_requests()
    else:
        raise ForbiddenError("Quote request access is not available to this role")
    return SuccessResponse(data=data)


@router.post("", response_model=SuccessResponse[QuoteRequestOut])
async def create_quote_request(
    payload: QuoteRequestCreate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("CUSTOMER"):
        raise ForbiddenError("Only customers can submit a quote request")
    data = await ShipmentService(session).create_quote_request(
        payload, requester_user_id=user.user_id
    )
    return SuccessResponse(data=data, message="Quote request submitted")


@router.patch("/{quote_request_id}", response_model=SuccessResponse[QuoteRequestOut])
async def update_quote_request(
    quote_request_id: UUID,
    payload: QuoteRequestUpdate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not any(user.has_role(role) for role in ("SALES_STAFF", "SALES_MANAGER", "ADMIN")):
        raise ForbiddenError("Only Sales can respond to quote requests")
    data = await ShipmentService(session).update_quote_request(
        quote_request_id, payload, actor_id=user.user_id
    )
    return SuccessResponse(data=data, message="Quote request updated")
