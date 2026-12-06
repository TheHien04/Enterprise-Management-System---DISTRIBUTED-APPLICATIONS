import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from backend.tests.conftest import auth_headers


@pytest.mark.integration
async def test_location_lookup_resolves_human_names_for_known_codes_and_customer_routes(
    http_client,
    ops01_headers,
    customer01_headers,
    sale01_headers,
):
    path = "/api/v1/operations/locations/lookup?codes=VNSGN%2CVNHPH"
    expected = {
        "VNSGN": "Ho Chi Minh City",
        "VNHPH": "Haiphong",
    }

    for headers in (ops01_headers, customer01_headers):
        response = await http_client.get(path, headers=headers)
        assert response.status_code == 200, response.text
        locations = {row["code"]: row["name"] for row in response.json()["data"]}
        assert locations == expected

    sales_locations = await http_client.get(path, headers=sale01_headers)
    assert sales_locations.status_code == 200, sales_locations.text
    locations = {row["code"]: row["name"] for row in sales_locations.json()["data"]}
    assert locations == expected


@pytest.mark.integration
async def test_shipment_visibility_flow_is_authenticated_idempotent_and_event_backed(
    http_client,
    ops01_headers,
    sale01_headers,
):
    suffix = uuid4().hex[:12].upper()
    now = datetime.now(UTC)
    create = await http_client.post(
        "/api/v1/operations/shipments",
        headers=ops01_headers,
        json={
            "shipment_reference": f"SHP-{suffix}",
            "carrier_name": "Coursework Carrier",
            "tracking_reference": f"CONT-{suffix}",
            "customer_reference": "CUS-REF-001",
            "origin_location_code": "VNSGN",
            "destination_location_code": "VNHPH",
            "planned_departure_at": (now + timedelta(hours=2)).isoformat(),
            "planned_arrival_at": (now + timedelta(days=4)).isoformat(),
            "priority": "HIGH",
        },
    )
    assert create.status_code == 200, create.text
    shipment = create.json()["data"]
    assert shipment["status"] == "PLANNED"
    assert shipment["risk_level"] == "ON_TRACK"

    duplicate_reference = await http_client.post(
        "/api/v1/operations/shipments",
        headers=ops01_headers,
        json={
            "shipment_reference": f"SHP-{suffix}",
            "carrier_name": "Coursework Carrier",
            "tracking_reference": f"CONT-DUP-{suffix}",
            "origin_location_code": "VNSGN",
            "destination_location_code": "VNHPH",
            "planned_departure_at": (now + timedelta(hours=2)).isoformat(),
            "planned_arrival_at": (now + timedelta(days=4)).isoformat(),
        },
    )
    assert duplicate_reference.status_code == 409

    event_body = {
        "event_type": "TRANSPORT",
        "event_classifier_code": "ACT",
        "event_code": "DEPA",
        "milestone": "DEPARTED",
        "event_datetime": (now - timedelta(minutes=10)).isoformat(),
        "event_location_code": "VNSGN",
        "description": "Manual test event: transport departed origin",
        "provider_event_id": f"manual-event-{suffix}",
    }
    event_response = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/events",
        headers=ops01_headers,
        json=event_body,
    )
    assert event_response.status_code == 200, event_response.text
    first_event = event_response.json()["data"]
    assert first_event["source_provider"] == "MANUAL"

    replay = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/events",
        headers=ops01_headers,
        json=event_body,
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["data"]["id"] == first_event["id"]

    conflicting_replay = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/events",
        headers=ops01_headers,
        json={**event_body, "description": "Conflicting content with the same source ID"},
    )
    assert conflicting_replay.status_code == 409

    detail = await http_client.get(
        f"/api/v1/operations/shipments/{shipment['id']}", headers=ops01_headers
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["shipment"]["status"] == "IN_TRANSIT"
    assert len(detail.json()["data"]["events"]) == 1

    exception_event = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/events",
        headers=ops01_headers,
        json={
            "event_type": "SHIPMENT",
            "event_classifier_code": "ACT",
            "event_code": "HOLD",
            "milestone": "CUSTOMS_HOLD",
            "event_datetime": datetime.now(UTC).isoformat(),
            "event_location_code": "VNSGN",
            "description": "Customs inspection requires additional documents",
            "provider_event_id": f"manual-exception-{suffix}",
        },
    )
    assert exception_event.status_code == 200, exception_event.text

    notifications = []
    for _ in range(24):
        response = await http_client.get(
            "/api/v1/notifications?user_id=ops01", headers=ops01_headers
        )
        assert response.status_code == 200, response.text
        notifications = response.json()["data"]
        if any(
            item["event_type"] == "SHIPMENT_EXCEPTION" and item["reference_id"] == shipment["id"]
            for item in notifications
        ):
            break
        await asyncio.sleep(0.5)
    assert any(
        item["event_type"] == "SHIPMENT_EXCEPTION"
        and item["reference_id"] == shipment["id"]
        and "Customs inspection" in item["body"]
        for item in notifications
    )

    sales_access = await http_client.get("/api/v1/operations/shipments", headers=sale01_headers)
    assert sales_access.status_code == 403

    unknown_location = await http_client.post(
        "/api/v1/operations/shipments",
        headers=ops01_headers,
        json={
            "shipment_reference": f"SHP-UNKNOWN-{suffix}",
            "carrier_name": "Coursework Carrier",
            "tracking_reference": f"CONT-UNKNOWN-{suffix}",
            "origin_location_code": "ZZZZZ",
            "destination_location_code": "VNSGN",
            "planned_departure_at": (now + timedelta(hours=2)).isoformat(),
            "planned_arrival_at": (now + timedelta(days=4)).isoformat(),
        },
    )
    assert unknown_location.status_code == 422

    director_headers = await auth_headers(http_client, "director01")
    director_read = await http_client.get(
        f"/api/v1/operations/shipments/{shipment['id']}", headers=director_headers
    )
    assert director_read.status_code == 200
