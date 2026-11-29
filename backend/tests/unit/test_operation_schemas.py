import importlib.util
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[3]
SCHEMAS_PATH = ROOT / "backend/services/operation-service/app/schemas/operation.py"
spec = importlib.util.spec_from_file_location("operation_schemas", SCHEMAS_PATH)
schemas = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = schemas
spec.loader.exec_module(schemas)
PeriodCreate = schemas.PeriodCreate
VolumeCreate = schemas.VolumeCreate


@pytest.mark.parametrize("period", ["2026-00", "2026-13"])
def test_invalid_calendar_periods_are_rejected(period):
    with pytest.raises(ValidationError):
        PeriodCreate(period=period)


def test_volume_record_date_must_match_period_and_location_codes_are_normalized():
    with pytest.raises(ValidationError, match="fall within"):
        VolumeCreate(
            contract_code="CTR-001",
            service_code="DV003",
            quantity=1,
            record_date="2026-09-30",
            period="2026-08",
        )

    payload = VolumeCreate(
        contract_code="CTR-001",
        service_code="DV004",
        quantity=1,
        record_date="2026-08-30",
        period="2026-08",
        origin_location_code="vnsgn",
        destination_location_code="vnhph",
    )
    assert payload.origin_location_code == "VNSGN"
    assert payload.destination_location_code == "VNHPH"


@pytest.mark.parametrize("quantity", [0, -1, float("nan"), float("inf")])
def test_volume_quantities_must_be_positive_finite_numbers(quantity):
    with pytest.raises(ValidationError):
        VolumeCreate(
            contract_code="CTR-001",
            service_code="DV003",
            quantity=quantity,
            record_date="2026-08-30",
            period="2026-08",
        )
