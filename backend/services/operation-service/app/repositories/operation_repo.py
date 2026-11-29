from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import BillingPeriod, LogisticsLocation, VolumeRecord


class PeriodRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_all(self) -> list[BillingPeriod]:
        result = await self.session.scalars(
            select(BillingPeriod).order_by(BillingPeriod.period.desc())
        )
        return list(result)

    async def get_by_period(self, period: str) -> BillingPeriod | None:
        result = await self.session.scalars(
            select(BillingPeriod).where(BillingPeriod.period == period)
        )
        return result.first()

    async def add(self, billing_period: BillingPeriod) -> BillingPeriod:
        self.session.add(billing_period)
        await self.session.flush()
        return billing_period


class VolumeRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_all(
        self, contract_code: str | None = None, period: str | None = None
    ) -> list[VolumeRecord]:
        stmt = select(VolumeRecord).order_by(VolumeRecord.record_date)
        if contract_code:
            stmt = stmt.where(VolumeRecord.contract_code == contract_code)
        if period:
            stmt = stmt.where(VolumeRecord.period == period)
        result = await self.session.scalars(stmt)
        return list(result)

    async def add(self, record: VolumeRecord) -> VolumeRecord:
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_by_id(self, volume_id) -> VolumeRecord | None:
        return await self.session.get(VolumeRecord, volume_id)


class LocationRepository:
    APPROVED_STATUSES = ("AA", "AC", "AF", "AI", "AM", "AQ", "AS")

    def __init__(self, session: AsyncSession):
        self.session = session

    async def search(
        self,
        *,
        country_code: str | None,
        query: str | None,
        function: str | None,
        approved_only: bool,
        limit: int,
        offset: int,
    ) -> list[LogisticsLocation]:
        stmt = select(LogisticsLocation).order_by(
            LogisticsLocation.country_code, LogisticsLocation.name, LogisticsLocation.code
        )
        if country_code:
            stmt = stmt.where(LogisticsLocation.country_code == country_code.upper())
        if approved_only:
            stmt = stmt.where(LogisticsLocation.status.in_(self.APPROVED_STATUSES))
        if query:
            term = f"%{query.strip()}%"
            stmt = stmt.where(
                LogisticsLocation.code.ilike(term)
                | LogisticsLocation.name.ilike(term)
                | LogisticsLocation.name_ascii.ilike(term)
                | LogisticsLocation.alternate_names.ilike(term)
            )
        if function:
            stmt = stmt.where(func.substr(LogisticsLocation.functions, int(function), 1) != "-")
        result = await self.session.scalars(stmt.limit(limit).offset(offset))
        return list(result)

    async def get_many(self, codes: list[str]) -> dict[str, LogisticsLocation]:
        if not codes:
            return {}
        result = await self.session.scalars(
            select(LogisticsLocation).where(LogisticsLocation.code.in_(set(codes)))
        )
        return {location.code: location for location in result}
