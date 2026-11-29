import json
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[3]
OPERATION_SERVICE = ROOT / "backend/services/operation-service"
sys.path.insert(0, str(OPERATION_SERVICE))

from app.integrations.fedex_tracking import FedExTrackingClient, map_fedex_response
from app.integrations.fedex_webhook import map_fedex_aiv_webhook


def _provider_response():
    return {
        "output": {
            "completeTrackResults": [
                {
                    "trackingNumber": "999999999999",
                    "trackResults": [
                        {
                            "dateAndTimes": [
                                {
                                    "type": "ESTIMATED_DELIVERY",
                                    "dateTime": "2026-12-04T17:00:00-05:00",
                                }
                            ],
                            "scanEvents": [
                                {
                                    "date": "2026-12-02T08:30:00-05:00",
                                    "eventType": "DL",
                                    "eventDescription": "Delivered",
                                    "eventLocation": {"city": "Memphis", "countryCode": "US"},
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    }


def test_fedex_response_maps_actual_scan_and_eta_to_deduplicable_events():
    snapshot = map_fedex_response(_provider_response(), "999999999999")

    assert len(snapshot.events) == 2
    actual, eta = snapshot.events
    assert actual.milestone == "DELIVERED"
    assert actual.event_classifier_code == "ACT"
    assert actual.event_location_code is None
    assert "Memphis, US" in actual.description
    assert actual.provider_event_id.startswith("fdx-")
    assert eta.milestone == "ARRIVED"
    assert eta.event_classifier_code == "EST"
    assert snapshot.estimated_arrival_at.isoformat() == "2026-12-04T22:00:00+00:00"


@pytest.mark.asyncio
async def test_fedex_client_obtains_oauth_and_requests_detailed_scans():
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/oauth/token":
            assert request.content.decode().startswith("grant_type=client_credentials")
            return httpx.Response(200, json={"access_token": "test-token", "expires_in": 3600})
        assert request.url.path == "/track/v1/trackingnumbers"
        assert request.headers["authorization"] == "Bearer test-token"
        assert json.loads(request.content)["includeDetailedScans"] is True
        return httpx.Response(200, json=_provider_response())

    client = FedExTrackingClient(
        "test-key",
        "test-secret",
        environment="sandbox",
        transport=httpx.MockTransport(handler),
    )
    snapshot = await client.track("999999999999")

    assert len(requests) == 2
    assert snapshot.events[0].milestone == "DELIVERED"


def test_fedex_client_rejects_unknown_environment_and_skips_timezone_less_scans():
    with pytest.raises(ValueError, match="sandbox or production"):
        FedExTrackingClient("key", "secret", environment="custom")

    payload = _provider_response()
    payload["output"]["completeTrackResults"][0]["trackResults"][0]["scanEvents"][0]["date"] = (
        "2026-12-02T08:30:00"
    )
    assert map_fedex_response(payload, "999999999999").events[0].event_classifier_code == "EST"


def test_fedex_aiv_maps_current_previous_and_eta_events_without_sensitive_address_data():
    payload = {
        "scanEvent": {
            "eventCode": "OD",
            "eventCreateTime": "2026-12-02T12:00:00-05:00",
            "eventDescription": "Out for delivery",
            "location": {
                "locationId": "SEA",
                "locationContactAndAddress": {
                    "contact": {"personName": "Private Recipient", "phoneNumber": "555-0100"},
                    "address": {
                        "streetLines": ["Secret Street 1"],
                        "city": "Seattle",
                        "stateOrProvinceCode": "WA",
                        "countryCode": "US",
                    },
                },
            },
            "previousEvents": [
                {
                    "eventCode": "PU",
                    "eventCreateTime": "2026-12-01T08:30:00-05:00",
                    "eventDescription": "Picked up",
                }
            ],
        },
        "trackResult": {
            "trackingInfo": {"currentTrackingInfo": {"trackingNumber": "123456789012"}},
            "estimatedDeliveryDate": {"newDate": {"begins": "2026-12-03T17:00:00-05:00"}},
        },
    }

    snapshot = map_fedex_aiv_webhook(payload)
    replay = map_fedex_aiv_webhook(payload)

    assert snapshot.tracking_number == "123456789012"
    assert [event.milestone for event in snapshot.events] == [
        "PICKED_UP",
        "DEPARTED",
        "ARRIVED",
    ]
    assert [event.event_classifier_code for event in snapshot.events] == ["ACT", "ACT", "EST"]
    assert [event.provider_event_id for event in snapshot.events] == [
        event.provider_event_id for event in replay.events
    ]
    assert "Seattle, WA, US" in snapshot.events[1].description
    assert "Secret Street" not in snapshot.events[1].description
    assert "Private Recipient" not in snapshot.events[1].description
    assert "555-0100" not in snapshot.events[1].description


def test_fedex_delivery_exception_and_out_for_delivery_are_not_misclassified_as_delivered():
    payload = _provider_response()
    scan = payload["output"]["completeTrackResults"][0]["trackResults"][0]["scanEvents"][0]
    scan["eventType"] = "OD"
    scan["eventDescription"] = "Out for delivery"
    assert map_fedex_response(payload, "999999999999").events[0].milestone == "DEPARTED"

    scan["eventType"] = "EX"
    scan["eventDescription"] = "Delivery exception due to weather"
    assert map_fedex_response(payload, "999999999999").events[0].milestone == "EXCEPTION"
