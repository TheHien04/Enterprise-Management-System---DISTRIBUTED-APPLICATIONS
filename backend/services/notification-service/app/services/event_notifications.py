from uuid import NAMESPACE_URL, uuid5


def build_notification_payload(event_type: str | None, payload: dict) -> dict | None:
    """Map domain events to user notifications only when a recipient and action exist."""
    if not event_type:
        return None

    if event_type == "SHIPMENT_CREATED":
        return None

    if event_type == "SHIPMENT_EVENT_RECORDED":
        if (
            payload.get("event_classifier_code") != "ACT"
            or payload.get("milestone") not in {"EXCEPTION", "CUSTOMS_HOLD", "CANCELLED"}
            or not payload.get("actor_id")
        ):
            return None
        milestone = str(payload["milestone"]).replace("_", " ").title()
        return {
            "user_id": str(payload["actor_id"]),
            "title": f"Shipment {milestone.lower()}: {payload.get('shipment_reference', 'shipment')}",
            "body": str(payload.get("description") or "An actual shipment exception was recorded."),
            "event_type": "SHIPMENT_EXCEPTION",
            "reference_id": payload.get("shipment_id"),
            "source_event_id": payload.get("_event_id"),
        }

    recipient = payload.get("user_id") or payload.get("submitted_by")
    if not isinstance(recipient, str):
        return None
    recipient = recipient.strip()
    if not recipient or len(recipient) > 128:
        return None

    return {
        "user_id": recipient,
        "title": str(payload.get("title") or event_type.replace("_", " ").title()),
        "body": str(payload.get("body") or payload.get("message") or ""),
        "event_type": event_type,
        "reference_id": payload.get("reference_id"),
        "source_event_id": payload.get("_event_id"),
    }


def build_customer_shipment_notification(event_type: str | None, payload: dict) -> dict | None:
    """Create a sanitized customer update only for an explicitly mapped portal identity."""
    if event_type != "SHIPMENT_EVENT_RECORDED":
        return None
    milestone = payload.get("milestone")
    customer_user_id = payload.get("customer_user_id")
    source_event_id = payload.get("_event_id")
    if (
        payload.get("event_classifier_code") != "ACT"
        or milestone
        not in {
            "PICKED_UP",
            "DEPARTED",
            "ARRIVED",
            "DELIVERED",
            "EXCEPTION",
            "CUSTOMS_HOLD",
            "CANCELLED",
        }
        or not customer_user_id
        or not source_event_id
    ):
        return None

    public_status = {
        "PICKED_UP": "picked up",
        "DEPARTED": "departed a location",
        "ARRIVED": "arrived at a location",
        "DELIVERED": "delivered",
        "EXCEPTION": "needs attention",
        "CUSTOMS_HOLD": "is awaiting customs clearance",
        "CANCELLED": "was cancelled",
    }[milestone]
    customer_event_id = str(uuid5(NAMESPACE_URL, f"{source_event_id}:{customer_user_id}"))
    return {
        "user_id": str(customer_user_id),
        "title": f"Shipment update: {payload.get('shipment_reference', 'shipment')}",
        "body": f"Your shipment {public_status}. Open Shipment visibility for the latest status.",
        "event_type": "SHIPMENT_UPDATE",
        "reference_id": payload.get("shipment_id"),
        "source_event_id": customer_event_id,
    }
