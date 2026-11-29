from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.exceptions import ForbiddenError
from udpt_common.internal_auth import verify_internal_service
from udpt_common.responses import SuccessResponse

from app.core.deps import get_db
from app.repositories.audit_repo import AuditRepository
from app.schemas.audit import AuditLogCreate, AuditLogOut
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit", tags=["Audit"])


def _service(session: AsyncSession) -> AuditService:
    return AuditService(AuditRepository(session))


@router.get("", response_model=SuccessResponse[list[AuditLogOut]])
async def list_audit_logs(
    entity_type: str | None = Query(None),
    entity_id: str | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    session: AsyncSession = Depends(get_db),
):
    service = _service(session)
    if entity_type and entity_id:
        data = await service.list_by_entity(entity_type, entity_id)
    else:
        data = await service.list_recent(limit=limit)
    return SuccessResponse(data=data)


@router.post("", response_model=SuccessResponse[AuditLogOut])
async def create_audit_log(
    request: Request,
    payload: AuditLogCreate,
    session: AsyncSession = Depends(get_db),
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
):
    if (
        not x_internal_service
        or not x_internal_service.endswith("-service")
        or not verify_internal_service(
            x_internal_service,
            x_internal_timestamp,
            x_internal_signature,
            method=request.method,
            path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
            body=await request.body(),
        )
    ):
        raise ForbiddenError("Signed service assertion required")
    data = await _service(session).log(payload)
    return SuccessResponse(data=data, message="Audit log created")
