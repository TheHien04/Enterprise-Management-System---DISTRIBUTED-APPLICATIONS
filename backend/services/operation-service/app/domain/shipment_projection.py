from datetime import UTC, datetime, timedelta


def compute_shipment_projection(shipment, events, *, now: datetime | None = None) -> dict:
    """Project operational status and explainable deadline risk from normalized events."""
    current_time = now or datetime.now(UTC)
    actual_events = sorted(
        (event for event in events if event.event_classifier_code == "ACT"),
        key=lambda event: event.event_datetime,
    )

    status = "PLANNED"
    for event in actual_events:
        if event.milestone == "CANCELLED":
            status = "CANCELLED"
        elif event.milestone == "DELIVERED":
            status = "DELIVERED"
        elif event.milestone in {"EXCEPTION", "CUSTOMS_HOLD"}:
            status = "EXCEPTION"
        elif status not in {"DELIVERED", "CANCELLED"} and event.milestone in {
            "PICKED_UP",
            "DEPARTED",
            "ARRIVED",
        }:
            status = "IN_TRANSIT"

    estimated_arrivals = [
        event
        for event in events
        if event.event_classifier_code == "EST" and event.milestone == "ARRIVED"
    ]
    latest_estimate = (
        max(
            estimated_arrivals,
            key=lambda event: (event.created_at or event.event_datetime, event.event_datetime),
        )
        if estimated_arrivals
        else None
    )
    estimated_arrival_at = latest_estimate.event_datetime if latest_estimate else None
    estimated_arrival_source = latest_estimate.source_provider if latest_estimate else None
    latest_event = (
        max(
            events,
            key=lambda event: (event.event_datetime, event.created_at or event.event_datetime),
        )
        if events
        else None
    )

    if status == "DELIVERED":
        risk_level, risk_reason = "DELIVERED", "Actual delivery event recorded"
    elif status == "CANCELLED":
        risk_level, risk_reason = "EXCEPTION", "Shipment is cancelled"
    elif status == "EXCEPTION":
        risk_level, risk_reason = "EXCEPTION", "An exception or customs hold is recorded"
    elif estimated_arrival_at and estimated_arrival_at > shipment.planned_arrival_at:
        late_minutes = int(
            (estimated_arrival_at - shipment.planned_arrival_at).total_seconds() // 60
        )
        source_label = (
            "Carrier ETA" if estimated_arrival_source not in {None, "MANUAL"} else "Recorded ETA"
        )
        risk_level, risk_reason = (
            "LATE",
            f"{source_label} is {late_minutes} minutes after planned delivery",
        )
    elif current_time > shipment.planned_arrival_at:
        risk_level, risk_reason = (
            "LATE",
            "Planned delivery time has passed without a delivery event",
        )
    elif shipment.planned_arrival_at - current_time <= timedelta(hours=24):
        risk_level, risk_reason = "WATCH", "Planned delivery window is within 24 hours"
    else:
        risk_level, risk_reason = "ON_TRACK", "No deadline risk rule is currently triggered"

    return {
        "status": status,
        "risk_level": risk_level,
        "risk_reason": risk_reason,
        "estimated_arrival_at": estimated_arrival_at,
        "estimated_arrival_source": estimated_arrival_source,
        "last_event_at": latest_event.event_datetime if latest_event else None,
        "last_event_code": latest_event.event_code if latest_event else None,
        "event_count": len(events),
    }
