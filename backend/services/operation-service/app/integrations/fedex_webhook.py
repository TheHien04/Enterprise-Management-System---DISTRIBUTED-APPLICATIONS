"""Normalize public FedEx AIV payloads without retaining sensitive raw fields."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from app.integrations.fedex_tracking import FedExTrackingError, _parse_datetime
from app.schemas.shipment import ShipmentEventCreate


@dataclass(frozen=True)
class FedExWebhookSnapshot:
    tracking_number: str
    events: list[ShipmentEventCreate]


def _stable_event_id(tracking_number: str, event: dict[str, Any]) -> str:
    location = event.get("location")
    stable = {
        "tracking_number": tracking_number,
        "event_code": event.get("eventCode"),
        "event_create_time": event.get("eventCreateTime"),
        "event_description": event.get("eventDescription"),
        "location_id": location.get("locationId") if isinstance(location, dict) else None,
    }
    digest = hashlib.sha256(
        json.dumps(stable, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return f"fdx-aiv-{digest}"


def _event_location(event: dict[str, Any]) -> str:
    location = event.get("location")
    if not isinstance(location, dict):
        return ""
    contact_address = location.get("locationContactAndAddress")
    address = (
        contact_address.get("address")
        if isinstance(contact_address, dict)
        else location.get("address")
    )
    if not isinstance(address, dict):
        return ""
    # Exclude street, recipient, company, phone, postal code, and all POD details.
    parts = [
        str(address.get(key) or "").strip()
        for key in ("city", "stateOrProvinceCode", "countryCode")
    ]
    return ", ".join(part for part in parts if part)[:160]


def _event_milestone(event: dict[str, Any]) -> str:
    code = str(event.get("eventCode") or "").upper()
    description = str(event.get("eventDescription") or "").upper()
    combined = f"{code} {description}"
    if "CANCEL" in combined or code in {"CA", "CN"}:
        return "CANCELLED"
    if any(token in combined for token in ("CUSTOMS", "CLEARANCE HOLD")):
        return "CUSTOMS_HOLD"
    if any(
        token in combined for token in ("EXCEPTION", "DELAY", "HOLD", "UNDELIVERABLE", "WEATHER")
    ):
        return "EXCEPTION"
    if code == "DL" or description.startswith("DELIVERED") or "PACKAGE DELIVERED" in description:
        return "DELIVERED"
    if "PICKUP" in combined or "PICKED UP" in combined or code in {"PU", "PX"}:
        return "PICKED_UP"
    if "OUT FOR DELIVERY" in combined or code in {"OD", "OF"}:
        return "DEPARTED"
    if any(token in combined for token in ("ARRIVAL", "ARRIVED", "AT LOCAL FACILITY")) or code in {
        "AR",
        "AA",
    }:
        return "ARRIVED"
    if any(
        token in combined for token in ("DEPARTURE", "DEPARTED", "IN TRANSIT", "ON THE WAY")
    ) or code in {"DP", "IT"}:
        return "DEPARTED"
    return "OTHER"


def _event_code(milestone: str, provider_code: str) -> str:
    return {
        "DELIVERED": "DLVD",
        "CUSTOMS_HOLD": "HOLD",
        "EXCEPTION": "EXCP",
        "PICKED_UP": "PICK",
        "ARRIVED": "ARRI",
        "DEPARTED": "DEPA",
        "CANCELLED": "CANC",
    }.get(milestone, provider_code[:4].upper() or "OTHR")


def _map_scan_event(tracking_number: str, raw: Any) -> ShipmentEventCreate | None:
    if not isinstance(raw, dict):
        return None
    occurred_at = _parse_datetime(raw.get("eventCreateTime"))
    if occurred_at is None:
        return None
    provider_code = str(raw.get("eventCode") or "").strip()
    milestone = _event_milestone(raw)
    description = str(raw.get("eventDescription") or "FedEx tracking event").strip()
    place = _event_location(raw)
    if place:
        description = f"{description} · {place}"
    return ShipmentEventCreate(
        event_type="TRANSPORT",
        event_classifier_code="ACT",
        event_code=_event_code(milestone, provider_code),
        milestone=milestone,
        event_datetime=occurred_at,
        event_location_code=None,
        description=description[:500],
        provider_event_id=_stable_event_id(tracking_number, raw),
    )


def _estimated_delivery(track_result: dict[str, Any]):
    estimates: list[Any] = []
    for field in ("estimatedDeliveryDate", "predictiveEdd"):
        predicted = track_result.get(field)
        if isinstance(predicted, dict):
            new_date = predicted.get("newDate")
            if isinstance(new_date, dict):
                estimates.append(new_date.get("begins"))
    for item in track_result.get("dateAndTimes") or []:
        if not isinstance(item, dict):
            continue
        date_time = item.get("dateAndTime")
        if not isinstance(date_time, dict):
            continue
        kind = str(date_time.get("type") or "").upper()
        if any(token in kind for token in ("ESTIMATED", "PREDICTED", "COMMIT")):
            time_range = date_time.get("dateTimeRange")
            if isinstance(time_range, dict):
                estimates.append(time_range.get("begins"))
    for value in estimates:
        parsed = _parse_datetime(value)
        if parsed is not None:
            return parsed
    return None


def map_fedex_aiv_webhook(payload: dict[str, Any]) -> FedExWebhookSnapshot:
    """Map scanEvent, previousEvents, and ETA from FedEx's TrackingID schema."""
    track_result = payload.get("trackResult")
    if not isinstance(track_result, dict):
        raise FedExTrackingError("FedEx AIV payload has no trackResult")
    tracking_info = track_result.get("trackingInfo")
    current_info = (
        tracking_info.get("currentTrackingInfo") if isinstance(tracking_info, dict) else None
    )
    tracking_number = current_info.get("trackingNumber") if isinstance(current_info, dict) else None
    if not isinstance(tracking_number, str) or not tracking_number.strip():
        raise FedExTrackingError("FedEx AIV payload has no current tracking number")
    tracking_number = tracking_number.strip()
    if len(tracking_number) > 100:
        raise FedExTrackingError("FedEx AIV tracking number is too long")

    events: list[ShipmentEventCreate] = []
    scan_event = payload.get("scanEvent")
    if isinstance(scan_event, dict):
        for previous in scan_event.get("previousEvents") or []:
            mapped = _map_scan_event(tracking_number, previous)
            if mapped:
                events.append(mapped)
        mapped = _map_scan_event(tracking_number, scan_event)
        if mapped:
            events.append(mapped)

    eta = _estimated_delivery(track_result)
    if eta:
        eta_digest = hashlib.sha256(f"{tracking_number}:{eta.isoformat()}".encode()).hexdigest()
        events.append(
            ShipmentEventCreate(
                event_type="SHIPMENT",
                event_classifier_code="EST",
                event_code="ARRI",
                milestone="ARRIVED",
                event_datetime=eta,
                description="FedEx estimated delivery time",
                provider_event_id=f"fdx-aiv-eta-{eta_digest}",
            )
        )
    return FedExWebhookSnapshot(tracking_number=tracking_number, events=events)
