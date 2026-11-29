from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.exceptions import ForbiddenError
from udpt_common.internal_auth import verify_internal_service
from udpt_common.responses import SuccessResponse

from app.core.deps import get_db
from app.repositories.price_list_repo import PriceListRepository
from app.schemas.internal import WorkflowStatusCallback
from app.services.price_list_service import PriceListService

router = APIRouter(prefix="/internal", tags=["Internal"])


@router.post("/workflow-status", response_model=SuccessResponse[dict])
async def workflow_status(
    request: Request,
    payload: WorkflowStatusCallback,
    session: AsyncSession = Depends(get_db),
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
):
    if x_internal_service != "workflow-service" or not verify_internal_service(
        x_internal_service,
        x_internal_timestamp,
        x_internal_signature,
        method=request.method,
        path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
        body=await request.body(),
    ):
        raise ForbiddenError("Internal endpoint only")
    data = await PriceListService(PriceListRepository(session)).apply_workflow_status(payload)
    return SuccessResponse(data={"id": str(data.id), "status": data.status})
