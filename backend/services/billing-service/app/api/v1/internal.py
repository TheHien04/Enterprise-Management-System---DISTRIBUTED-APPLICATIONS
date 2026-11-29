from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.exceptions import ForbiddenError
from udpt_common.internal_auth import verify_internal_service
from udpt_common.responses import SuccessResponse

from app.core.deps import get_db
from app.repositories.billing_repo import BillingSheetRepository
from app.schemas.billing import WorkflowStatusCallback
from app.services.billing_service import BillingSheetService

router = APIRouter(prefix="/internal", tags=["Internal"], include_in_schema=False)


@router.post("/workflow-status", response_model=SuccessResponse[dict])
async def workflow_status_callback(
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
    sheet = await BillingSheetService(BillingSheetRepository(session)).apply_workflow_status(
        payload
    )
    return SuccessResponse(
        data={"id": str(sheet.id), "approval_status": sheet.approval_status},
        message="Billing sheet status synced from workflow",
    )


@router.post("/billing-sheets/{sheet_id}/complete-esign", response_model=SuccessResponse[dict])
async def esign_status_callback(
    request: Request,
    sheet_id: UUID,
    success: bool = Query(True),
    session: AsyncSession = Depends(get_db),
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
):
    if x_internal_service != "esign-service" or not verify_internal_service(
        x_internal_service,
        x_internal_timestamp,
        x_internal_signature,
        method=request.method,
        path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
        body=await request.body(),
    ):
        raise ForbiddenError("Internal endpoint only")
    sheet = await BillingSheetService(BillingSheetRepository(session)).complete_esign(
        sheet_id, success=success, actor_id=x_internal_service
    )
    return SuccessResponse(
        data={"id": str(sheet.id), "signing_status": sheet.signing_status},
        message="E-sign result synced from signing service",
    )
