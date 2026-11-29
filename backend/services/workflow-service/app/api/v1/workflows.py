from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.audit_helper import log_audit
from udpt_common.deps import RequestUser, get_request_user
from udpt_common.exceptions import ConflictError, ForbiddenError, NotFoundError
from udpt_common.internal_auth import verify_internal_service
from udpt_common.responses import SuccessResponse

from app.core.config import settings
from app.core.deps import get_db
from app.repositories.workflow_repo import WorkflowRepository
from app.schemas.workflow import (
    WorkflowActionRequest,
    WorkflowOut,
    WorkflowProgress,
    WorkflowStartRequest,
)
from app.services.workflow_engine import WorkflowEngine

router = APIRouter(prefix="/workflows", tags=["Workflows"])


def _engine(session: AsyncSession) -> WorkflowEngine:
    return WorkflowEngine(WorkflowRepository(session))


@router.post("/start", response_model=SuccessResponse[WorkflowOut])
async def start_workflow(
    request: Request,
    payload: WorkflowStartRequest,
    session: AsyncSession = Depends(get_db),
    x_idempotency_key: str | None = Header(default=None),
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
):
    allowed_document_types = {
        "contract-service": {"CONTRACT", "APPENDIX"},
        "pricing-service": {"PRICE_LIST"},
        "billing-service": {"BILLING_SHEET"},
    }
    if payload.document_type not in allowed_document_types.get(
        x_internal_service or "", set()
    ) or not verify_internal_service(
        x_internal_service,
        x_internal_timestamp,
        x_internal_signature,
        method=request.method,
        path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
        body=await request.body(),
    ):
        raise ForbiddenError("Workflow start is reserved for the owning domain service")
    data = await _engine(session).start(payload, idempotency_key=x_idempotency_key)
    return SuccessResponse(data=data, message="Workflow started")


@router.get("/outbox/stats", response_model=SuccessResponse[dict])
async def outbox_stats(
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("DIRECTOR"):
        raise ForbiddenError("Director access required")
    from sqlalchemy import func as sqlfunc
    from sqlalchemy import select

    from app.db.base import OutboxEvent

    pending = await session.scalar(
        select(sqlfunc.count()).select_from(OutboxEvent).where(OutboxEvent.status == "PENDING")
    )
    published = await session.scalar(
        select(sqlfunc.count()).select_from(OutboxEvent).where(OutboxEvent.status == "PUBLISHED")
    )
    return SuccessResponse(data={"pending": int(pending or 0), "published": int(published or 0)})


@router.get("/outbox/status-deliveries", response_model=SuccessResponse[list[dict]])
async def list_status_deliveries(
    status: str | None = Query(
        default=None, pattern="^(PENDING|PROCESSING|DELIVERED|DEAD_LETTER)$"
    ),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("DIRECTOR") and not user.has_role("ADMIN"):
        raise ForbiddenError("Director or admin access required")
    rows = await WorkflowRepository(session).list_status_deliveries(status=status, limit=limit)
    return SuccessResponse(
        data=[
            {
                "id": str(row.id),
                "workflow_id": str(row.workflow_id),
                "workflow_version": row.workflow_version,
                "document_type": row.document_type,
                "document_id": row.document_id,
                "workflow_status": row.workflow_status,
                "status": row.status,
                "attempts": row.attempts,
                "last_error_type": row.last_error_type,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
            }
            for row in rows
        ]
    )


@router.post("/outbox/status-deliveries/{delivery_id}/replay", response_model=SuccessResponse[dict])
async def replay_status_delivery(
    delivery_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("ADMIN"):
        raise ForbiddenError("Admin access required to replay a dead-letter callback")
    delivery = await WorkflowRepository(session).get_status_delivery_for_update(delivery_id)
    if not delivery:
        raise NotFoundError("Workflow status delivery not found")
    if delivery.status != "DEAD_LETTER":
        raise ConflictError("Only dead-letter workflow callbacks can be replayed")

    before = {"status": delivery.status, "attempts": delivery.attempts}
    delivery.status = "PENDING"
    delivery.attempts = 0
    delivery.next_attempt_at = datetime.now(UTC)
    delivery.lease_expires_at = None
    delivery.last_error_type = None
    delivery.delivered_at = None
    await log_audit(
        service_name="workflow-service",
        entity_type="WORKFLOW_STATUS_DELIVERY",
        entity_id=str(delivery.id),
        action="REPLAY",
        actor_id=user.user_id,
        before_state=before,
        after_state={"status": delivery.status, "attempts": delivery.attempts},
        note=f"Replayed {delivery.workflow_status} callback for {delivery.document_type} {delivery.document_id}",
        audit_service_url=settings.audit_service_url,
    )
    return SuccessResponse(
        data={"id": str(delivery.id), "status": delivery.status},
        message="Workflow status callback queued for replay",
    )


@router.get("/inbox", response_model=SuccessResponse[list[WorkflowOut]])
async def workflow_inbox(
    role: str = Query(...),
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role(role):
        raise ForbiddenError("Inbox role must match the signed-in user")
    data = await _engine(session).inbox(role, user_id=user.user_id)
    return SuccessResponse(data=data)


@router.get(
    "/document/{document_type}/{document_id}/history", response_model=SuccessResponse[list[dict]]
)
async def document_workflow_history(
    document_type: str,
    document_id: str,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    logs = await _engine(session).get_document_history(document_type, document_id, user)
    data = [
        {
            "step_num": log.step_num,
            "action": log.action,
            "actor_id": log.actor_id,
            "actor_role": log.actor_role,
            "comment": log.comment,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]
    return SuccessResponse(data=data)


@router.get("/{workflow_id}", response_model=SuccessResponse[WorkflowProgress])
async def get_workflow(
    workflow_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    data = await _engine(session).get_progress(workflow_id, user)
    return SuccessResponse(data=data)


@router.post("/{workflow_id}/approve", response_model=SuccessResponse[WorkflowOut])
async def approve_workflow(
    workflow_id: UUID,
    payload: WorkflowActionRequest,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
    version: int | None = Query(default=None),
):
    data = await _engine(session).approve(workflow_id, user, payload.comment, version)
    return SuccessResponse(data=data, message="Step approved")


@router.post("/{workflow_id}/reject", response_model=SuccessResponse[WorkflowOut])
async def reject_workflow(
    workflow_id: UUID,
    payload: WorkflowActionRequest,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
    version: int | None = Query(default=None),
):
    data = await _engine(session).reject(workflow_id, user, payload.comment, version)
    return SuccessResponse(data=data, message="Workflow rejected")


@router.post("/{workflow_id}/request-revision", response_model=SuccessResponse[WorkflowOut])
async def request_revision(
    workflow_id: UUID,
    payload: WorkflowActionRequest,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
    version: int | None = Query(default=None),
):
    data = await _engine(session).request_revision(workflow_id, user, payload.comment, version)
    return SuccessResponse(data=data, message="Revision requested")
