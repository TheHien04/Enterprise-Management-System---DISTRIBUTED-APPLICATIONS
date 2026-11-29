from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.deps import RequestUser, get_request_user
from udpt_common.responses import SuccessResponse

from app.core.deps import get_db
from app.repositories.operation_repo import LocationRepository, PeriodRepository, VolumeRepository
from app.schemas.operation import (
    LocationOut,
    PeriodCreate,
    PeriodOut,
    VolumeCreate,
    VolumeOut,
    VolumeUpdate,
)
from app.services.operation_service import PeriodService, VolumeService

router = APIRouter(tags=["Operations"])


def _period_service(session: AsyncSession) -> PeriodService:
    return PeriodService(PeriodRepository(session))


def _volume_service(session: AsyncSession) -> VolumeService:
    return VolumeService(
        VolumeRepository(session), PeriodRepository(session), LocationRepository(session)
    )


@router.get("/locations", response_model=SuccessResponse[list[LocationOut]])
async def list_locations(
    country_code: str | None = Query(
        default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"
    ),
    q: str | None = Query(default=None, min_length=2, max_length=100),
    function: str | None = Query(default=None, pattern=r"^[1-8]$"),
    approved_only: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10_000),
    session: AsyncSession = Depends(get_db),
):
    data = await LocationRepository(session).search(
        country_code=country_code,
        query=q,
        function=function,
        approved_only=approved_only,
        limit=limit,
        offset=offset,
    )
    return SuccessResponse(data=data)


@router.get("/locations/lookup", response_model=SuccessResponse[list[LocationOut]])
async def lookup_locations_by_code(
    codes: str = Query(
        ..., min_length=5, max_length=599, pattern=r"^[A-Za-z]{5}(,[A-Za-z]{5}){0,99}$"
    ),
    session: AsyncSession = Depends(get_db),
):
    """Resolve location codes already present in records into readable names."""
    requested_codes = list(dict.fromkeys(code.upper() for code in codes.split(",")))
    found = await LocationRepository(session).get_many(requested_codes)
    return SuccessResponse(data=[found[code] for code in requested_codes if code in found])


@router.get("/periods", response_model=SuccessResponse[list[PeriodOut]])
async def list_periods(session: AsyncSession = Depends(get_db)):
    data = await _period_service(session).list_periods()
    return SuccessResponse(data=data)


@router.post("/periods", response_model=SuccessResponse[PeriodOut])
async def create_period(
    payload: PeriodCreate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    data = await _period_service(session).create_period(payload, actor_id=user.user_id)
    return SuccessResponse(data=data, message="Period created")


@router.post("/periods/{period}/lock", response_model=SuccessResponse[PeriodOut])
async def lock_period(
    period: str,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    data = await _period_service(session).lock_period(period, actor_id=user.user_id)
    return SuccessResponse(data=data, message="Period locked")


@router.get("/volumes", response_model=SuccessResponse[list[VolumeOut]])
async def list_volumes(
    contract_code: str | None = Query(None),
    period: str | None = Query(None),
    session: AsyncSession = Depends(get_db),
):
    data = await _volume_service(session).list_volumes(contract_code=contract_code, period=period)
    return SuccessResponse(data=data)


@router.post("/volumes", response_model=SuccessResponse[VolumeOut])
async def create_volume(
    payload: VolumeCreate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    data = await _volume_service(session).create_volume(payload, actor_id=user.user_id)
    return SuccessResponse(data=data, message="Volume record created")


@router.patch("/volumes/{volume_id}", response_model=SuccessResponse[VolumeOut])
async def update_volume(
    volume_id: UUID,
    payload: VolumeUpdate,
    session: AsyncSession = Depends(get_db),
    user: RequestUser = Depends(get_request_user),
):
    data = await _volume_service(session).update_volume(volume_id, payload, actor_id=user.user_id)
    return SuccessResponse(data=data, message="Volume record updated")
