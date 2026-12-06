import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from backend.tests.conftest import auth_headers


async def _create_shipment(client, headers, suffix: str) -> dict:
    now = datetime.now(UTC)
    response = await client.post(
        "/api/v1/operations/shipments",
        headers=headers,
        json={
            "shipment_reference": f"SHP-{suffix}",
            "carrier_name": "Coursework Carrier",
            "tracking_reference": f"CONT-{suffix}",
            "customer_reference": f"PRIVATE-{suffix}",
            "origin_location_code": "VNSGN",
            "destination_location_code": "VNHPH",
            "planned_departure_at": (now + timedelta(hours=2)).isoformat(),
            "planned_arrival_at": (now + timedelta(days=4)).isoformat(),
            "priority": "HIGH",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


@pytest.mark.integration
async def test_customer_mapping_is_admin_only_scoped_and_generates_sanitized_updates(
    http_client, ops01_headers, admin01_headers
):
    suffix = uuid4().hex[:12].upper()
    customer_headers = await auth_headers(http_client, "customer01")
    assigned = await _create_shipment(http_client, ops01_headers, suffix)
    unassigned = await _create_shipment(http_client, ops01_headers, f"OTHER-{suffix}")

    assign = await http_client.patch(
        f"/api/v1/operations/shipments/{assigned['id']}/customer-access",
        headers=admin01_headers,
        json={
            "customer_user_id": "customer01",
            "verification_note": f"verified-customer-ticket-{suffix}",
        },
    )
    assert assign.status_code == 200, assign.text
    assert "customer_user_id" not in assign.json()["data"]

    access = await http_client.get(
        f"/api/v1/operations/shipments/{assigned['id']}/customer-access",
        headers=admin01_headers,
    )
    assert access.status_code == 200, access.text
    assert access.json()["data"]["customer_user_id"] == "customer01"

    forbidden_mapping = await http_client.get(
        f"/api/v1/operations/shipments/{assigned['id']}/customer-access",
        headers=ops01_headers,
    )
    assert forbidden_mapping.status_code == 403

    staff_detail = await http_client.get(
        f"/api/v1/operations/shipments/{assigned['id']}", headers=ops01_headers
    )
    assert staff_detail.status_code == 200, staff_detail.text
    assert "customer_user_id" not in staff_detail.json()["data"]["shipment"]

    customer_list = await http_client.get(
        "/api/v1/operations/shipments/customer", headers=customer_headers
    )
    assert customer_list.status_code == 200, customer_list.text
    customer_rows = customer_list.json()["data"]["items"]
    customer_ids = {row["id"] for row in customer_rows}
    assert assigned["id"] in customer_ids
    assert unassigned["id"] not in customer_ids
    assert all("customer_reference" not in row and "created_by" not in row for row in customer_rows)

    denied_detail = await http_client.get(
        f"/api/v1/operations/shipments/customer/{unassigned['id']}",
        headers=customer_headers,
    )
    assert denied_detail.status_code == 404

    sensitive_description = f"INTERNAL-CUSTOMS-NOTE-{suffix}"
    event = await http_client.post(
        f"/api/v1/operations/shipments/{assigned['id']}/events",
        headers=ops01_headers,
        json={
            "event_type": "TRANSPORT",
            "event_classifier_code": "ACT",
            "event_code": "PICK",
            "milestone": "PICKED_UP",
            "event_datetime": datetime.now(UTC).isoformat(),
            "event_location_code": "VNSGN",
            "description": sensitive_description,
            "provider_event_id": f"customer-event-{suffix}",
        },
    )
    assert event.status_code == 200, event.text

    customer_detail = await http_client.get(
        f"/api/v1/operations/shipments/customer/{assigned['id']}",
        headers=customer_headers,
    )
    assert customer_detail.status_code == 200, customer_detail.text
    public_events = customer_detail.json()["data"]["events"]
    assert public_events[0]["description"] == "Shipment picked up"
    assert sensitive_description not in str(customer_detail.json())

    notifications = []
    for _ in range(24):
        response = await http_client.get(
            "/api/v1/notifications?user_id=customer01", headers=customer_headers
        )
        assert response.status_code == 200, response.text
        notifications = response.json()["data"]
        if any(
            item["event_type"] == "SHIPMENT_UPDATE" and item["reference_id"] == assigned["id"]
            for item in notifications
        ):
            break
        await asyncio.sleep(0.5)
    update = next(
        item
        for item in notifications
        if item["event_type"] == "SHIPMENT_UPDATE" and item["reference_id"] == assigned["id"]
    )
    assert sensitive_description not in update["body"]


@pytest.mark.integration
async def test_reefer_sensor_auth_idempotency_threshold_alert_and_readback(
    http_client, ops01_headers, admin01_headers
):
    suffix = uuid4().hex[:12].upper()
    customer_headers = await auth_headers(http_client, "customer01")
    shipment = await _create_shipment(http_client, ops01_headers, suffix)
    assignment = await http_client.patch(
        f"/api/v1/operations/shipments/{shipment['id']}/customer-access",
        headers=admin01_headers,
        json={"customer_user_id": "customer01", "verification_note": f"sensor-test-{suffix}"},
    )
    assert assignment.status_code == 200, assignment.text

    provision = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/reefer-devices",
        headers=admin01_headers,
        json={
            "device_reference": f"REEFER-{suffix}",
            "minimum_temperature_c": 2,
            "maximum_temperature_c": 8,
        },
    )
    assert provision.status_code == 200, provision.text
    issued = provision.json()["data"]
    assert issued["token_displayed_once"] is True
    assert "token_hash" not in issued["device"]
    assert issued["token"]

    device_list = await http_client.get(
        f"/api/v1/operations/shipments/{shipment['id']}/reefer-devices",
        headers=ops01_headers,
    )
    assert device_list.status_code == 200, device_list.text
    assert any(item["id"] == issued["device"]["id"] for item in device_list.json()["data"])
    assert "token_hash" not in str(device_list.json())

    now = datetime.now(UTC).isoformat()
    in_range = {
        "source_event_id": f"reading-ok-{suffix}",
        "temperature_c": 4.2,
        "humidity_pct": 61,
        "observed_at": now,
    }
    endpoint = f"/api/v1/webhooks/reefer-devices/{issued['device']['id']}/readings"
    sensor_headers = {"Authorization": f"Bearer {issued['token']}"}
    oversized_body = json.dumps(in_range).encode() + b" " * 16_384
    oversized = await http_client.post(
        endpoint,
        headers={**sensor_headers, "Content-Type": "application/json"},
        content=oversized_body,
    )
    assert oversized.status_code == 413

    accepted = await http_client.post(endpoint, headers=sensor_headers, json=in_range)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["data"]["within_range"] is True

    replay = await http_client.post(endpoint, headers=sensor_headers, json=in_range)
    assert replay.status_code == 200, replay.text
    assert replay.json()["data"]["id"] == accepted.json()["data"]["id"]

    conflict = await http_client.post(
        endpoint,
        headers=sensor_headers,
        json={**in_range, "temperature_c": 5.1},
    )
    assert conflict.status_code == 409

    invalid_credential = await http_client.post(
        endpoint,
        headers={"Authorization": "Bearer invalid-device-token"},
        json={**in_range, "source_event_id": f"reading-bad-auth-{suffix}"},
    )
    assert invalid_credential.status_code == 404

    invalid_timestamp = await http_client.post(
        endpoint,
        headers=sensor_headers,
        json={
            **in_range,
            "source_event_id": f"reading-future-{suffix}",
            "observed_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )
    assert invalid_timestamp.status_code == 422

    out_of_range = {
        "source_event_id": f"reading-hot-{suffix}",
        "temperature_c": 10.5,
        "humidity_pct": 65,
        "observed_at": datetime.now(UTC).isoformat(),
    }
    alert = await http_client.post(endpoint, headers=sensor_headers, json=out_of_range)
    assert alert.status_code == 200, alert.text
    assert alert.json()["data"]["within_range"] is False

    operation_detail = await http_client.get(
        f"/api/v1/operations/shipments/{shipment['id']}", headers=ops01_headers
    )
    assert operation_detail.status_code == 200, operation_detail.text
    assert any(
        item["source_provider"] == "IOT"
        and item["event_code"] == "TEMP"
        and "10.50 C" in item["description"]
        for item in operation_detail.json()["data"]["events"]
    )

    reading_list = await http_client.get(
        f"/api/v1/operations/shipments/{shipment['id']}/reefer-readings",
        headers=ops01_headers,
    )
    assert reading_list.status_code == 200, reading_list.text
    assert len(reading_list.json()["data"]) == 2

    customer_notifications = []
    for _ in range(24):
        response = await http_client.get(
            "/api/v1/notifications?user_id=customer01", headers=customer_headers
        )
        assert response.status_code == 200, response.text
        customer_notifications = response.json()["data"]
        if any(
            item["event_type"] == "SHIPMENT_UPDATE" and item["reference_id"] == shipment["id"]
            for item in customer_notifications
        ):
            break
        await asyncio.sleep(0.5)
    assert any(
        item["event_type"] == "SHIPMENT_UPDATE"
        and item["reference_id"] == shipment["id"]
        and "temperature" not in item["body"].lower()
        for item in customer_notifications
    )

    rotate_denied = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/reefer-devices/{issued['device']['id']}/rotate",
        headers=ops01_headers,
    )
    assert rotate_denied.status_code == 403

    rotation = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/reefer-devices/{issued['device']['id']}/rotate",
        headers=admin01_headers,
    )
    assert rotation.status_code == 200, rotation.text
    rotated = rotation.json()["data"]
    assert rotated["token"] != issued["token"]
    old_token_rejected = await http_client.post(
        endpoint,
        headers=sensor_headers,
        json={**in_range, "source_event_id": f"after-rotation-{suffix}"},
    )
    assert old_token_rejected.status_code == 404

    new_token = rotated["token"]
    revoke = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/reefer-devices/{issued['device']['id']}/revoke",
        headers=admin01_headers,
    )
    assert revoke.status_code == 200, revoke.text
    assert revoke.json()["data"]["active"] is False
    revoked_token_rejected = await http_client.post(
        endpoint,
        headers={"Authorization": f"Bearer {new_token}"},
        json={**in_range, "source_event_id": f"after-revoke-{suffix}"},
    )
    assert revoked_token_rejected.status_code == 404


@pytest.mark.integration
async def test_fedex_connector_is_explicitly_disabled_without_server_credentials(
    http_client, ops01_headers
):
    integrations = await http_client.get(
        "/api/v1/operations/shipments/integrations", headers=ops01_headers
    )
    assert integrations.status_code == 200, integrations.text
    if integrations.json()["data"]["fedex_enabled"]:
        pytest.skip(
            "A real FedEx tenant is configured; provider sync must use its approved sandbox"
        )

    suffix = uuid4().hex[:12].upper()
    fedex_payload = {
        "shipment_reference": f"SHP-FDX-{suffix}",
        "carrier_name": "FedEx",
        "tracking_reference": f"FDX-{suffix}",
        "origin_location_code": "VNSGN",
        "destination_location_code": "VNHPH",
        "planned_departure_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        "planned_arrival_at": (datetime.now(UTC) + timedelta(days=4)).isoformat(),
    }
    created = await http_client.post(
        "/api/v1/operations/shipments", headers=ops01_headers, json=fedex_payload
    )
    assert created.status_code == 200, created.text
    sync = await http_client.post(
        f"/api/v1/operations/shipments/{created.json()['data']['id']}/sync",
        headers=ops01_headers,
    )
    assert sync.status_code == 503
