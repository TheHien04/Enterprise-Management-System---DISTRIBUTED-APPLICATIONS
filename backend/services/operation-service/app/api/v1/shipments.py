import json
import logging
import re
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.deps import RequestUser, get_request_user
from udpt_common.exceptions import ForbiddenError
from udpt_common.internal_auth import verify_internal_service
from udpt_common.responses import SuccessResponse

from app.core.config import settings
from app.core.deps import get_db
from app.core.uploads import (
    MAX_SHIPMENT_DOCUMENT_BYTES,
    scan_shipment_document,
    validate_shipment_pdf,
)
from app.integrations.fedex_tracking import FedExTrackingError
from app.schemas.shipment import (
    CarrierIntegrationStatus,
    CarrierSyncOut,
    CustomerAccessOut,
    CustomerAccessUpdate,
    CustomerShipmentDetailOut,
    CustomerShipmentPageOut,
    DocumentType,
    PublicShipmentTrackingOut,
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
from app.services.shipment_service import ShipmentService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/shipments", tags=["Shipment Visibility"])
fedex_webhook_router = APIRouter(tags=["FedEx AIV Webhook"])


@router.get("/public/{reference}", response_model=SuccessResponse[PublicShipmentTrackingOut])
async def public_shipment_tracking(
    reference: str,
    request: Request,
    x_internal_service: str | None = Header(default=None),
    x_internal_timestamp: str | None = Header(default=None),
    x_internal_signature: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db),
):
    if (
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,99}", reference)
        or not verify_internal_service(
            x_internal_service,
            x_internal_timestamp,
            x_internal_signature,
            method=request.method,
            path=request.url.path,
        )
        or x_internal_service != "api-gateway"
    ):
        raise ForbiddenError("Authenticated API gateway required")
    data = await ShipmentService(session).get_public_tracking(reference)
    return SuccessResponse(data=data)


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


@router.get("/customer", response_model=SuccessResponse[CustomerShipmentPageOut])
async def list_customer_shipments(
    q: str | None = Query(default=None, min_length=2, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("CUSTOMER"):
        raise ForbiddenError("Customer portal role required")
    items, has_more = await ShipmentService(session).list_customer_shipments(
        user.user_id, query=q.strip() if q and q.strip() else None, limit=limit, offset=offset
    )
    next_offset = offset + limit if has_more else None
    data = {
        "items": items,
        "limit": limit,
        "offset": offset,
        "has_more": has_more,
        "next_offset": next_offset,
    }
    return SuccessResponse(data=data)


@router.get("/claims", response_model=SuccessResponse[list[ShipmentClaimOut]])
async def list_shipment_claims(
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if user.has_role("CUSTOMER"):
        data = await ShipmentService(session).list_claims(customer_user_id=user.user_id)
    elif any(user.has_role(role) for role in ("OPERATIONS", "ADMIN")):
        data = await ShipmentService(session).list_claims()
    else:
        raise ForbiddenError("Shipment claim access is not available to this role")
    return SuccessResponse(data=data)


@router.post("/{shipment_id}/claims", response_model=SuccessResponse[ShipmentClaimOut])
async def create_shipment_claim(
    shipment_id: UUID,
    payload: ShipmentClaimCreate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not user.has_role("CUSTOMER"):
        raise ForbiddenError("Only customers can submit a shipment claim")
    data = await ShipmentService(session).create_customer_claim(
        shipment_id, payload, customer_user_id=user.user_id
    )
    return SuccessResponse(data=data, message="Shipment claim submitted")


@router.patch("/claims/{claim_id}", response_model=SuccessResponse[ShipmentClaimOut])
async def update_shipment_claim(
    claim_id: UUID,
    payload: ShipmentClaimUpdate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not any(user.has_role(role) for role in ("OPERATIONS", "ADMIN")):
        raise ForbiddenError("Only Operations can update shipment claims")
    data = await ShipmentService(session).update_claim(claim_id, payload, actor_id=user.user_id)
    return SuccessResponse(data=data, message="Claim updated")


@router.get("/documents", response_model=SuccessResponse[list[ShipmentDocumentOut]])
async def list_shipment_documents(
    shipment_id: UUID | None = None,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    is_customer = user.has_role("CUSTOMER")
    if not is_customer and not any(user.has_role(role) for role in ("OPERATIONS", "ADMIN")):
        raise ForbiddenError("Shipment document access is not available to this role")
    data = await ShipmentService(session).list_documents(
        shipment_id=shipment_id,
        customer_user_id=user.user_id if is_customer else None,
    )
    return SuccessResponse(data=data)


@router.post("/{shipment_id}/documents", response_model=SuccessResponse[ShipmentDocumentOut])
async def upload_shipment_document(
    shipment_id: UUID,
    document_type: DocumentType = Form(...),
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    if not any(user.has_role(role) for role in ("OPERATIONS", "ADMIN")):
        raise ForbiddenError("Only Operations can upload shipment documents")
    content = await file.read(MAX_SHIPMENT_DOCUMENT_BYTES + 1)
    file_name = validate_shipment_pdf(file.filename, file.content_type, content)
    scan_shipment_document(
        content,
        host=settings.clamav_host,
        port=settings.clamav_port,
        timeout_seconds=settings.clamav_timeout_seconds,
    )
    service = ShipmentService(session)
    await service.get_shipment(shipment_id)
    object_key = f"shipments/{shipment_id}/{uuid4().hex}_{file_name}"
    from udpt_common.storage import get_minio_client, upload_bytes

    try:
        upload_bytes(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            bucket=settings.shipment_documents_bucket,
            object_name=object_key,
            data=content,
            content_type="application/pdf",
            secure=settings.minio_secure,
        )
    except Exception as exc:
        logger.warning("Shipment document storage unavailable error_type=%s", type(exc).__name__)
        from udpt_common.exceptions import ServiceUnavailableError

        raise ServiceUnavailableError("Document storage is temporarily unavailable") from exc
    try:
        data = await service.add_document(
            shipment_id,
            document_type=document_type,
            file_name=file_name,
            object_key=object_key,
            size_bytes=len(content),
            actor_id=user.user_id,
        )
    except Exception:
        try:
            get_minio_client(
                settings.minio_endpoint,
                settings.minio_access_key,
                settings.minio_secret_key,
                settings.minio_secure,
            ).remove_object(settings.shipment_documents_bucket, object_key)
        except Exception as cleanup_exc:
            logger.warning(
                "Orphan shipment document cleanup failed error_type=%s",
                type(cleanup_exc).__name__,
            )
        raise
    return SuccessResponse(data=data, message="Shipment document uploaded")


@router.get("/documents/{document_id}/download")
async def download_shipment_document(
    document_id: UUID,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    is_customer = user.has_role("CUSTOMER")
    if not is_customer and not any(user.has_role(role) for role in ("OPERATIONS", "ADMIN")):
        raise ForbiddenError("Shipment document access is not available to this role")
    document = await ShipmentService(session).get_authorized_document(
        document_id, customer_user_id=user.user_id if is_customer else None
    )
    from udpt_common.storage import get_minio_client

    client = get_minio_client(
        settings.minio_endpoint,
        settings.minio_access_key,
        settings.minio_secret_key,
        settings.minio_secure,
    )
    try:
        stored = client.get_object(settings.shipment_documents_bucket, document.object_key)
        content = stored.read()
        stored.close()
        stored.release_conn()
    except Exception as exc:
        logger.warning("Shipment document read failed error_type=%s", type(exc).__name__)
        from udpt_common.exceptions import ServiceUnavailableError

        raise ServiceUnavailableError("Document storage is temporarily unavailable") from exc
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(document.file_name)}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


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
