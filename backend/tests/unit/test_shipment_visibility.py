import importlib.util
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[3]
OPERATION_SERVICE = ROOT / "backend/services/operation-service/app"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


projection = _load_module(
    "shipment_projection_under_test",
    OPERATION_SERVICE / "domain/shipment_projection.py",
)
schemas = _load_module(
    "shipment_schemas_under_test",
    OPERATION_SERVICE / "schemas/shipment.py",
)


def _shipment(*, arrival: datetime | None = None):
    return SimpleNamespace(planned_arrival_at=arrival or datetime(2026, 12, 10, tzinfo=UTC))


def _event(
    *,
    code: str,
    milestone: str,
    event_time: datetime,
    classifier: str = "ACT",
    created_at: datetime | None = None,
    provider: str = "MANUAL",
):
    return SimpleNamespace(
        event_code=code,
        milestone=milestone,
        event_datetime=event_time,
        event_classifier_code=classifier,
        source_provider=provider,
        created_at=created_at or event_time,
    )


def test_projection_uses_actual_milestones_and_keeps_estimated_arrival_separate():
    planned = datetime(2026, 12, 10, tzinfo=UTC)
    now = datetime(2026, 12, 1, tzinfo=UTC)
    events = [
        _event(code="DEPA", milestone="DEPARTED", event_time=datetime(2026, 12, 1, tzinfo=UTC)),
        _event(
            code="ARRI",
            milestone="ARRIVED",
            event_time=datetime(2026, 12, 12, tzinfo=UTC),
            classifier="EST",
        ),
    ]

    result = projection.compute_shipment_projection(_shipment(arrival=planned), events, now=now)

    assert result["status"] == "IN_TRANSIT"
    assert result["risk_level"] == "LATE"
    assert result["estimated_arrival_at"] == datetime(2026, 12, 12, tzinfo=UTC)
    assert "after planned delivery" in result["risk_reason"]


def test_projection_uses_latest_observed_eta_even_when_carrier_moves_it_earlier():
    first_observation = datetime(2026, 12, 1, tzinfo=UTC)
    latest_observation = datetime(2026, 12, 2, tzinfo=UTC)
    events = [
        _event(
            code="ARRI",
            milestone="ARRIVED",
            event_time=datetime(2026, 12, 15, tzinfo=UTC),
            classifier="EST",
            created_at=first_observation,
            provider="FEDEX",
        ),
        _event(
            code="ARRI",
            milestone="ARRIVED",
            event_time=datetime(2026, 12, 8, tzinfo=UTC),
            classifier="EST",
            created_at=latest_observation,
            provider="FEDEX",
        ),
    ]

    result = projection.compute_shipment_projection(
        _shipment(arrival=datetime(2026, 12, 10, tzinfo=UTC)),
        events,
        now=datetime(2026, 12, 1, tzinfo=UTC),
    )

    assert result["estimated_arrival_at"] == datetime(2026, 12, 8, tzinfo=UTC)
    assert result["risk_level"] == "ON_TRACK"


def test_planned_and_estimated_events_do_not_advance_actual_shipment_status():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    events = [
        _event(
            code="ARRI",
            milestone="ARRIVED",
            event_time=datetime(2026, 12, 5, tzinfo=UTC),
            classifier="EST",
        ),
        _event(
            code="DEPA",
            milestone="DEPARTED",
            event_time=datetime(2026, 12, 2, tzinfo=UTC),
            classifier="PLN",
        ),
    ]

    result = projection.compute_shipment_projection(_shipment(), events, now=now)

    assert result["status"] == "PLANNED"
    assert result["risk_level"] == "ON_TRACK"
    assert result["event_count"] == 2


def test_delivered_actual_event_wins_over_an_overdue_deadline():
    events = [
        _event(code="DEPA", milestone="DEPARTED", event_time=datetime(2026, 12, 1, tzinfo=UTC)),
        _event(code="DLVD", milestone="DELIVERED", event_time=datetime(2026, 12, 3, tzinfo=UTC)),
    ]
    now = datetime(2026, 12, 20, tzinfo=UTC)

    result = projection.compute_shipment_projection(_shipment(), events, now=now)

    assert result["status"] == "DELIVERED"
    assert result["risk_level"] == "DELIVERED"


@pytest.mark.parametrize("milestone", ["EXCEPTION", "CUSTOMS_HOLD", "CANCELLED"])
def test_exception_and_cancellation_milestones_are_visible(milestone):
    event = _event(code="HOLD", milestone=milestone, event_time=datetime(2026, 12, 1, tzinfo=UTC))

    result = projection.compute_shipment_projection(
        _shipment(), [event], now=datetime(2026, 12, 1, tzinfo=UTC)
    )

    assert result["status"] == ("CANCELLED" if milestone == "CANCELLED" else "EXCEPTION")
    assert result["risk_level"] == "EXCEPTION"


def test_shipment_schema_normalizes_codes_and_rejects_naive_or_invalid_schedules():
    create = schemas.ShipmentCreate
    valid = create(
        shipment_reference="  shp-100  ",
        carrier_name="Carrier One",
        tracking_reference="CONT-100",
        origin_location_code="vnsgn",
        destination_location_code="vnhph",
        planned_departure_at="2026-12-01T10:00:00+07:00",
        planned_arrival_at="2026-12-03T10:00:00+07:00",
    )
    assert valid.shipment_reference == "SHP-100"
    assert valid.origin_location_code == "VNSGN"

    with pytest.raises(ValidationError, match="timezone"):
        create(
            shipment_reference="SHP-101",
            carrier_name="Carrier One",
            tracking_reference="CONT-101",
            origin_location_code="VNSGN",
            destination_location_code="VNHPH",
            planned_departure_at="2026-12-01T10:00:00",
            planned_arrival_at="2026-12-03T10:00:00+07:00",
        )

    with pytest.raises(ValidationError, match="later than"):
        create(
            shipment_reference="SHP-102",
            carrier_name="Carrier One",
            tracking_reference="CONT-102",
            origin_location_code="VNSGN",
            destination_location_code="VNHPH",
            planned_departure_at="2026-12-03T10:00:00+07:00",
            planned_arrival_at="2026-12-01T10:00:00+07:00",
        )


def test_quote_request_schema_normalizes_route_and_rejects_invalid_inputs():
    create = schemas.QuoteRequestCreate
    request = create(
        origin_location_code="vnsgn",
        destination_location_code="sgsin",
        transport_mode="SEA",
        ready_date=date.today() + timedelta(days=3),
        cargo_description="  2 pallets, 800 kg, non-hazardous  ",
    )
    assert request.origin_location_code == "VNSGN"
    assert request.destination_location_code == "SGSIN"
    assert request.cargo_description == "2 pallets, 800 kg, non-hazardous"
    assert request.dangerous_goods_status == "UNKNOWN"

    measured = create(
        origin_location_code="VNSGN",
        destination_location_code="SGSIN",
        transport_mode="SEA",
        ready_date=date.today() + timedelta(days=3),
        cargo_description="Two pallets of non-hazardous goods",
        package_count=2,
        gross_weight_kg="800.500",
        volume_cbm="1.250",
        dangerous_goods_status="NO",
        special_handling_instructions="  Keep dry  ",
    )
    assert measured.package_count == 2
    assert str(measured.gross_weight_kg) == "800.500"
    assert str(measured.volume_cbm) == "1.250"
    assert measured.special_handling_instructions == "Keep dry"
    quote_output = schemas.QuoteRequestOut(
        id="53e6b134-b877-470f-ae0a-052d4a3384b5",
        customer_id="18d2ef67-6e0f-4eb1-9df1-488caa4fa419",
        company_name="Example Freight",
        customer_verified=True,
        origin_location_code="VNSGN",
        destination_location_code="SGSIN",
        transport_mode="SEA",
        ready_date=date.today() + timedelta(days=3),
        cargo_description="Two pallets of non-hazardous goods",
        package_count=measured.package_count,
        gross_weight_kg=measured.gross_weight_kg,
        volume_cbm=measured.volume_cbm,
        dangerous_goods_status=measured.dangerous_goods_status,
        special_handling_instructions=measured.special_handling_instructions,
        status="NEW",
        response_note=None,
        created_at="2026-12-06T00:00:00Z",
        updated_at="2026-12-06T00:00:00Z",
    )
    serialized = quote_output.model_dump(mode="json")
    assert serialized["gross_weight_kg"] == 800.5
    assert serialized["volume_cbm"] == 1.25

    invalid_common = {
        "origin_location_code": "VNSGN",
        "destination_location_code": "SGSIN",
        "transport_mode": "SEA",
        "ready_date": date.today() + timedelta(days=1),
        "cargo_description": "Cargo for export",
    }
    with pytest.raises(ValidationError):
        create(**{**invalid_common, "company_name": "Customer supplied name"})
    with pytest.raises(ValidationError):
        create(**{**invalid_common, "cargo_description": "      "})
    with pytest.raises(ValidationError):
        create(**{**invalid_common, "gross_weight_kg": 0})
    with pytest.raises(ValidationError):
        create(**{**invalid_common, "volume_cbm": "10000000.000"})
    with pytest.raises(ValidationError):
        create(**{**invalid_common, "package_count": 100001})
    with pytest.raises(ValidationError):
        create(**{**invalid_common, "dangerous_goods_status": "MAYBE"})
    with pytest.raises(ValidationError):
        create(**{**invalid_common, "special_handling_instructions": "x" * 1001})
    with pytest.raises(ValidationError):
        create(**{**invalid_common, "destination_location_code": "VNSGN"})
    with pytest.raises(ValidationError, match="today or later"):
        create(**{**invalid_common, "ready_date": date.today() - timedelta(days=1)})


def test_event_schema_requires_timezone_and_four_character_code():
    event = schemas.ShipmentEventCreate(
        event_type="TRANSPORT",
        event_classifier_code="ACT",
        event_code="depa",
        milestone="DEPARTED",
        event_datetime="2026-12-01T11:00:00+07:00",
        event_location_code="vnsgn",
        description="Left origin terminal",
    )
    assert event.event_code == "DEPA"
    assert event.event_location_code == "VNSGN"

    with pytest.raises(ValidationError):
        schemas.ShipmentEventCreate(
            event_type="TRANSPORT",
            event_classifier_code="EST",
            event_code="AR",
            milestone="ARRIVED",
            event_datetime="2026-12-01T11:00:00",
            description="No timezone or valid event code",
        )


def test_customer_shipment_page_exposes_bounded_continuation_metadata():
    page = schemas.CustomerShipmentPageOut(
        items=[], limit=50, offset=100, has_more=True, next_offset=150
    )
    assert page.model_dump() == {
        "items": [],
        "limit": 50,
        "offset": 100,
        "has_more": True,
        "next_offset": 150,
    }

    with pytest.raises(ValidationError):
        schemas.CustomerShipmentPageOut(
            items=[], limit=50, offset=100, has_more=True, next_offset=None
        )
