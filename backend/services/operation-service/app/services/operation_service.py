from datetime import UTC, datetime

from udpt_common.audit_helper import log_audit
from udpt_common.config_loader import load_json_config
from udpt_common.exceptions import ConflictError, NotFoundError, ValidationError

from app.core.config import settings
from app.domain.state_registry import get_volume_period_state_machine
from app.models.entities import BillingPeriod, VolumeRecord
from app.repositories.operation_repo import LocationRepository, PeriodRepository, VolumeRepository
from app.schemas.operation import PeriodCreate, VolumeCreate


class PeriodService:
    def __init__(self, repo: PeriodRepository):
        self.repo = repo
        self.state_machine = get_volume_period_state_machine()

    async def list_periods(self):
        return await self.repo.list_all()

    async def create_period(self, payload: PeriodCreate, actor_id: str = "system"):
        if await self.repo.get_by_period(payload.period):
            raise ConflictError(
                f"Period {payload.period} already exists — choose it from the list below instead of creating again"
            )
        period = BillingPeriod(period=payload.period, status="OPEN")
        period = await self.repo.add(period)
        await log_audit(
            service_name="operation-service",
            entity_type="BILLING_PERIOD",
            entity_id=payload.period,
            action="CREATE",
            actor_id=actor_id,
            after_state=period.status,
            audit_service_url=settings.audit_service_url,
        )
        return period

    async def lock_period(self, period: str, actor_id: str = "system"):
        billing_period = await self.repo.get_by_period(period)
        if not billing_period:
            raise NotFoundError("Period not found")
        if billing_period.status == "LOCKED":
            raise ConflictError("Period is already locked")
        if billing_period.status == "OPEN":
            self.state_machine.assert_transition(billing_period.status, "RECONCILED")
            billing_period.status = "RECONCILED"
        self.state_machine.assert_transition(billing_period.status, "LOCKED")
        billing_period.status = "LOCKED"
        billing_period.locked_at = datetime.now(UTC)
        await log_audit(
            service_name="operation-service",
            entity_type="BILLING_PERIOD",
            entity_id=period,
            action="LOCK",
            actor_id=actor_id,
            after_state=billing_period.status,
            audit_service_url=settings.audit_service_url,
        )
        return billing_period


class VolumeService:
    def __init__(
        self,
        volume_repo: VolumeRepository,
        period_repo: PeriodRepository,
        location_repo: LocationRepository | None = None,
    ):
        self.volume_repo = volume_repo
        self.period_repo = period_repo
        self.location_repo = location_repo

    async def list_volumes(self, contract_code: str | None = None, period: str | None = None):
        return await self.volume_repo.list_all(contract_code=contract_code, period=period)

    async def create_volume(self, payload: VolumeCreate, actor_id: str = "system"):
        billing_period = await self.period_repo.get_by_period(payload.period)
        if not billing_period:
            raise ValidationError(f"Billing period not found: {payload.period}")
        if billing_period.status == "LOCKED":
            raise ValidationError("Cannot add volumes to a locked period")

        route_codes = [payload.origin_location_code, payload.destination_location_code]
        if payload.service_code == "DV004":
            if not all(route_codes):
                raise ValidationError(
                    "Transportation records require both origin and destination locations"
                )
            if payload.origin_location_code == payload.destination_location_code:
                raise ValidationError("Origin and destination locations must be different")
        elif any(route_codes):
            raise ValidationError(
                "Origin and destination are only valid for transportation service DV004"
            )

        location_codes = [code for code in [payload.location_code, *route_codes] if code]
        locations = await self.location_repo.get_many(location_codes) if self.location_repo else {}
        if len(locations) != len(set(location_codes)):
            missing = sorted(set(location_codes) - set(locations))
            raise ValidationError(f"Unknown UN/LOCODE location: {', '.join(missing)}")
        if self.location_repo:
            unapproved = sorted(
                code
                for code, location in locations.items()
                if location.status not in LocationRepository.APPROVED_STATUSES
            )
            if unapproved:
                raise ValidationError(
                    f"Location is not approved for operations: {', '.join(unapproved)}"
                )
            if payload.service_code == "DV004":
                non_road_locations = sorted(
                    code for code in route_codes if locations[code].functions[2] != "3"
                )
                if non_road_locations:
                    raise ValidationError(
                        "Domestic transportation routes require UN/LOCODE road function 3: "
                        + ", ".join(non_road_locations)
                    )
        record = VolumeRecord(**payload.model_dump())
        record = await self.volume_repo.add(record)
        await log_audit(
            service_name="operation-service",
            entity_type="VOLUME",
            entity_id=str(record.id),
            action="CREATE",
            actor_id=actor_id,
            after_state={
                "contract_code": record.contract_code,
                "period": record.period,
                "service_code": record.service_code,
                "quantity": float(record.quantity),
                "location_code": record.location_code,
                "origin_location_code": record.origin_location_code,
                "destination_location_code": record.destination_location_code,
            },
            audit_service_url=settings.audit_service_url,
        )
        return record

    async def update_volume(self, volume_id, payload, actor_id: str = "system"):
        from uuid import UUID

        record = await self.volume_repo.get_by_id(UUID(str(volume_id)))
        if not record:
            raise NotFoundError("Volume record not found")
        billing_period = await self.period_repo.get_by_period(record.period)
        if not billing_period or billing_period.status == "LOCKED":
            raise ValidationError("Cannot adjust volumes after period is locked (UC-05)")
        if billing_period.status not in {"OPEN", "RECONCILED"}:
            raise ValidationError("Period is not open for volume adjustments")
        before_qty = float(record.quantity)
        record.quantity = payload.quantity
        await log_audit(
            service_name="operation-service",
            entity_type="VOLUME",
            entity_id=str(record.id),
            action="UPDATE",
            actor_id=actor_id,
            before_state={"quantity": before_qty},
            after_state={"quantity": float(record.quantity)},
            audit_service_url=settings.audit_service_url,
        )
        return record


async def _seed_volume_block(session, period_repo, volume_repo, volumes_seed: dict) -> None:
    period_str = volumes_seed["period"]
    billing_period = await period_repo.get_by_period(period_str)
    if not billing_period:
        billing_period = await period_repo.add(
            BillingPeriod(period=period_str, status="RECONCILED")
        )
    existing = await volume_repo.list_all(
        contract_code=volumes_seed["contract_code"], period=period_str
    )
    existing_by_key = {
        (record.service_code, record.record_date.isoformat()): record for record in existing
    }
    for item in volumes_seed.get("records", []):
        record_date = datetime.strptime(item["date"], "%Y-%m-%d").date()
        existing_record = existing_by_key.get((item["service_code"], record_date.isoformat()))
        if existing_record:
            # Backfill only empty columns on known seed records; preserve operator-entered values.
            for field in ("location_code", "origin_location_code", "destination_location_code"):
                if getattr(existing_record, field) is None and item.get(field):
                    setattr(existing_record, field, item[field])
            continue
        if billing_period.status == "LOCKED":
            continue
        await volume_repo.add(
            VolumeRecord(
                contract_code=volumes_seed["contract_code"],
                service_code=item["service_code"],
                quantity=item["quantity"],
                record_date=record_date,
                period=period_str,
                location_code=item.get("location_code"),
                origin_location_code=item.get("origin_location_code"),
                destination_location_code=item.get("destination_location_code"),
            )
        )


async def seed_operation_data(session):
    period_repo = PeriodRepository(session)
    volume_repo = VolumeRepository(session)
    seed = load_json_config("seed_data.json")
    for key in ("volumes_aug_2026", "volumes_sep_2026"):
        volumes_seed = seed.get(key)
        if volumes_seed:
            await _seed_volume_block(session, period_repo, volume_repo, volumes_seed)
