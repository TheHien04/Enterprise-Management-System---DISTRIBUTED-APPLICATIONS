import importlib.util
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[3]
MODULE_PATH = ROOT / "backend/services/notification-service/app/services/event_notifications.py"
spec = importlib.util.spec_from_file_location("event_notifications_under_test", MODULE_PATH)
event_notifications = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = event_notifications
spec.loader.exec_module(event_notifications)

SCHEMA_PATH = ROOT / "backend/services/notification-service/app/schemas/notification.py"
schema_spec = importlib.util.spec_from_file_location("notification_schema_under_test", SCHEMA_PATH)
notification_schema = importlib.util.module_from_spec(schema_spec)
sys.modules[schema_spec.name] = notification_schema
schema_spec.loader.exec_module(notification_schema)
NotificationCreate = notification_schema.NotificationCreate


@pytest.mark.parametrize("event_type", [None, "SHIPMENT_CREATED"])
def test_shipment_creation_does_not_create_a_noisy_or_misrouted_notification(event_type):
    assert event_notifications.build_notification_payload(event_type, {"actor_id": "ops01"}) is None


@pytest.mark.parametrize("milestone", ["DEPARTED", "ARRIVED", "DELIVERED", "OTHER"])
def test_non_exception_shipment_events_do_not_create_notifications(milestone):
    payload = {
        "actor_id": "ops01",
        "event_classifier_code": "ACT",
        "milestone": milestone,
    }
    assert (
        event_notifications.build_notification_payload("SHIPMENT_EVENT_RECORDED", payload) is None
    )


def test_actual_shipment_exception_routes_to_the_recording_operations_user():
    payload = {
        "actor_id": "ops01",
        "event_classifier_code": "ACT",
        "milestone": "CUSTOMS_HOLD",
        "shipment_id": "shipment-123",
        "shipment_reference": "SHP-123",
        "description": "Customs inspection required",
        "_event_id": "kafka-event-123",
    }

    notification = event_notifications.build_notification_payload(
        "SHIPMENT_EVENT_RECORDED", payload
    )

    assert notification == {
        "user_id": "ops01",
        "title": "Shipment customs hold: SHP-123",
        "body": "Customs inspection required",
        "event_type": "SHIPMENT_EXCEPTION",
        "reference_id": "shipment-123",
        "source_event_id": "kafka-event-123",
    }


def test_planned_exception_does_not_alert_and_generic_notification_mapping_stays_compatible():
    planned_exception = {
        "actor_id": "ops01",
        "event_classifier_code": "EST",
        "milestone": "EXCEPTION",
    }
    assert (
        event_notifications.build_notification_payload("SHIPMENT_EVENT_RECORDED", planned_exception)
        is None
    )

    generic = event_notifications.build_notification_payload(
        "CONTRACT_SUBMITTED",
        {"submitted_by": "sale02", "body": "Review requested", "_event_id": "evt-1"},
    )
    assert generic["user_id"] == "sale02"
    assert generic["body"] == "Review requested"
    assert generic["source_event_id"] == "evt-1"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"user_id": None, "submitted_by": None},
        {"user_id": "   "},
        {"user_id": "x" * 129},
    ],
)
def test_generic_domain_events_without_a_valid_recipient_are_not_misrouted(payload):
    assert event_notifications.build_notification_payload("CONTRACT_SUBMITTED", payload) is None


def test_notification_create_normalizes_required_text_and_enforces_storage_limits():
    notification = NotificationCreate(user_id=" user-01 ", title=" Update ", body="Details")
    assert notification.user_id == "user-01"
    assert notification.title == "Update"

    for payload in (
        {"user_id": " " * 2, "title": "Update", "body": "Details"},
        {"user_id": "x" * 129, "title": "Update", "body": "Details"},
        {"user_id": "user-01", "title": "x" * 256, "body": "Details"},
        {"user_id": "user-01", "title": "Update", "body": "x" * 8193},
        {"user_id": "user-01", "title": "Update", "body": "Details", "reference_id": "x" * 65},
    ):
        with pytest.raises(ValidationError):
            NotificationCreate(**payload)


def test_customer_shipment_update_is_idempotent_and_does_not_expose_internal_description():
    payload = {
        "customer_user_id": "verified-customer-subject",
        "actor_id": "ops01",
        "event_classifier_code": "ACT",
        "milestone": "CUSTOMS_HOLD",
        "shipment_reference": "SHP-124",
        "shipment_id": "shipment-124",
        "description": "Internal note contains sensitive broker details",
        "_event_id": "outbox-event-124",
    }

    notification = event_notifications.build_customer_shipment_notification(
        "SHIPMENT_EVENT_RECORDED", payload
    )
    replay = event_notifications.build_customer_shipment_notification(
        "SHIPMENT_EVENT_RECORDED", payload
    )

    assert notification == replay
    assert notification["user_id"] == "verified-customer-subject"
    assert notification["event_type"] == "SHIPMENT_UPDATE"
    assert notification["source_event_id"] != payload["_event_id"]
    assert "sensitive broker details" not in notification["body"]


def test_customer_notification_requires_verified_identity_and_actual_event():
    event = {
        "customer_user_id": "verified-customer-subject",
        "event_classifier_code": "PLN",
        "milestone": "DEPARTED",
        "_event_id": "outbox-event-125",
    }
    assert (
        event_notifications.build_customer_shipment_notification("SHIPMENT_EVENT_RECORDED", event)
        is None
    )
    event["event_classifier_code"] = "ACT"
    assert (
        event_notifications.build_customer_shipment_notification(
            "SHIPMENT_EVENT_RECORDED", {**event, "customer_user_id": None}
        )
        is None
    )
