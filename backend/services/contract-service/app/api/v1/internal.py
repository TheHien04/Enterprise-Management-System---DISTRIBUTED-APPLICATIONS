from datetime import date

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.internal_auth import verify_internal_service
from udpt_common.responses import SuccessResponse

from app.core.deps import get_db
from app.repositories.customer_repo import (
    AppendixRepository,
    ContractRepository,
    CustomerRepository,
)
from app.schemas.customer import (
    AppendixOut,
    PortalCustomerIdentity,
    PortalSubjectResolve,
    WorkflowStatusCallback,
)
from app.services.customer_service import AppendixService, ContractService

router = APIRouter(prefix="/internal", tags=["Internal"], include_in_schema=False)


@router.get("/appendices", response_model=SuccessResponse[list[AppendixOut]])
async def list_effective_appendices(
    request: Request,
    contract_code: str = Query(...),
    as_of: date = Query(...),
    session: AsyncSession = Depends(get_db),
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
):
    if x_internal_service != "billing-service" or not verify_internal_service(
        x_internal_service,
        x_internal_timestamp,
        x_internal_signature,
        method=request.method,
        path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
        body=await request.body(),
    ):
        from udpt_common.exceptions import ForbiddenError

        raise ForbiddenError("Internal endpoint only")
    repo = AppendixRepository(session)
    data = await repo.list_effective_by_contract_code(contract_code, as_of)
    return SuccessResponse(data=data)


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
        from udpt_common.exceptions import ForbiddenError

        raise ForbiddenError("Internal endpoint only")
    service = ContractService(ContractRepository(session), CustomerRepository(session))
    if payload.document_type == "CONTRACT":
        contract = await service.apply_workflow_status(payload)
        return SuccessResponse(
            data={"id": str(contract.id), "status": contract.status},
            message="Contract status synced from workflow",
        )
    if payload.document_type == "APPENDIX":
        appendix = await AppendixService(
            AppendixRepository(session), ContractRepository(session)
        ).apply_workflow_status(payload)
        return SuccessResponse(
            data={"id": str(appendix.id), "status": appendix.status},
            message="Appendix status synced from workflow",
        )
    raise ForbiddenError("Unsupported document type")


@router.post(
    "/customer-portal-accounts/resolve",
    response_model=SuccessResponse[PortalCustomerIdentity | None],
)
async def resolve_customer_portal_identity(
    request: Request,
    payload: PortalSubjectResolve,
    session: AsyncSession = Depends(get_db),
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
):
    if x_internal_service != "operation-service" or not verify_internal_service(
        x_internal_service,
        x_internal_timestamp,
        x_internal_signature,
        method=request.method,
        path=request.url.path,
        body=await request.body(),
    ):
        from udpt_common.exceptions import ForbiddenError

        raise ForbiddenError("Internal endpoint only")

    customer = await CustomerRepository(session).get_active_customer_for_subject(
        payload.oidc_subject
    )
    if not customer:
        return SuccessResponse(data=None)
    return SuccessResponse(
        data=PortalCustomerIdentity(
            customer_id=customer.id,
            customer_code=customer.code,
            customer_name=customer.name,
            status=customer.status,
        )
    )
