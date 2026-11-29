from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.schemas.shipment import ShipmentEventCreate

_FEDEX_BASE_URLS = {
    "sandbox": "https://apis-sandbox.fedex.com",
    "production": "https://apis.fedex.com",
}


class FedExTrackingError(Exception):
    """Provider errors that can be returned without exposing credentials or payloads."""


@dataclass(frozen=True)
class FedExTrackingSnapshot:
    events: list[ShipmentEventCreate]
    estimated_arrival_at: datetime | None


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(UTC)


def _event_milestone(event: dict[str, Any]) -> str:
    code = str(event.get("eventType") or "").upper()
    description = str(event.get("eventDescription") or "").upper()
    combined = f"{code} {description}"
    if "CUSTOMS" in combined:
        return "CUSTOMS_HOLD"
    if any(token in combined for token in ("EXCEPTION", "DELAY", "HOLD", "UNDELIVERABLE")):
        return "EXCEPTION"
    if code == "DL" or description.startswith("DELIVERED") or "PACKAGE DELIVERED" in description:
        return "DELIVERED"
    if "PICKUP" in combined or "PICKED UP" in combined or code in {"PU", "PX"}:
        return "PICKED_UP"
    if "OUT FOR DELIVERY" in combined or code in {"OD", "OF"}:
        return "DEPARTED"
    if any(token in combined for token in ("ARRIVAL", "ARRIVED", "AT LOCAL FACILITY")):
        return "ARRIVED"
    if any(token in combined for token in ("DEPARTURE", "DEPARTED", "IN TRANSIT", "ON THE WAY")):
        return "DEPARTED"
    return "OTHER"


def _internal_code(milestone: str) -> str:
    return {
        "DELIVERED": "DLVD",
        "CUSTOMS_HOLD": "HOLD",
        "EXCEPTION": "EXCP",
        "PICKED_UP": "PICK",
        "ARRIVED": "ARRI",
        "DEPARTED": "DEPA",
    }.get(milestone, "OTHR")


def _event_id(tracking_number: str, event: dict[str, Any]) -> str:
    stable_fields = {
        "tracking_number": tracking_number,
        "date": event.get("date"),
        "event_type": event.get("eventType"),
        "description": event.get("eventDescription"),
        "location": event.get("eventLocation"),
    }
    return hashlib.sha256(
        httpx.Request("POST", "http://local.invalid", json=stable_fields).content
    ).hexdigest()[:64]


def map_fedex_response(data: dict[str, Any], tracking_number: str) -> FedExTrackingSnapshot:
    try:
        track_results = data["output"]["completeTrackResults"]
        result = next(
            item
            for item in track_results
            if item.get("trackingNumber") == tracking_number or item.get("trackResults")
        )["trackResults"][0]
    except (KeyError, IndexError, StopIteration, TypeError) as exc:
        raise FedExTrackingError("FedEx response did not include a tracking result") from exc

    events: list[ShipmentEventCreate] = []
    for raw_event in result.get("scanEvents") or []:
        if not isinstance(raw_event, dict):
            continue
        observed_at = _parse_datetime(raw_event.get("date"))
        if not observed_at:
            continue
        milestone = _event_milestone(raw_event)
        description = str(raw_event.get("eventDescription") or "Carrier scan")[:440]
        location = raw_event.get("eventLocation") or {}
        if isinstance(location, dict):
            city = str(location.get("city") or "").strip()
            country = str(location.get("countryCode") or "").strip()
            place = ", ".join(part for part in (city, country) if part)
            if place:
                description = f"{description} · {place}"[:500]
        events.append(
            ShipmentEventCreate(
                event_type="TRANSPORT",
                event_classifier_code="ACT",
                event_code=_internal_code(milestone),
                milestone=milestone,
                event_datetime=observed_at,
                event_location_code=None,
                description=description,
                provider_event_id=f"fdx-{_event_id(tracking_number, raw_event)}",
            )
        )

    estimated_arrival_at = None
    for date_time in result.get("dateAndTimes") or []:
        if not isinstance(date_time, dict):
            continue
        if str(date_time.get("type") or "").upper() in {
            "ESTIMATED_DELIVERY",
            "ESTIMATED_DELIVERY_DATE",
        }:
            estimated_arrival_at = _parse_datetime(date_time.get("dateTime"))
            if estimated_arrival_at:
                break
    if estimated_arrival_at:
        events.append(
            ShipmentEventCreate(
                event_type="SHIPMENT",
                event_classifier_code="EST",
                event_code="ARRI",
                milestone="ARRIVED",
                event_datetime=estimated_arrival_at,
                description="FedEx estimated delivery date",
                provider_event_id=f"fdx-eta-{estimated_arrival_at.strftime('%Y%m%dT%H%M%SZ')}",
            )
        )
    return FedExTrackingSnapshot(events=events, estimated_arrival_at=estimated_arrival_at)


class FedExTrackingClient:
    """FedEx Track API client; credentials are only read by the backend."""

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        *,
        environment: str = "sandbox",
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        if environment not in _FEDEX_BASE_URLS:
            raise ValueError("FedEx environment must be sandbox or production")
        self.api_key = api_key
        self.secret_key = secret_key
        self.base_url = _FEDEX_BASE_URLS[environment]
        self.transport = transport
        self._access_token: str | None = None
        self._token_expires_at = datetime.min.replace(tzinfo=UTC)

    async def _get_access_token(self, client: httpx.AsyncClient) -> str:
        if self._access_token and datetime.now(UTC) < self._token_expires_at:
            return self._access_token
        try:
            response = await client.post(
                f"{self.base_url}/oauth/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.api_key,
                    "client_secret": self.secret_key,
                },
            )
            response.raise_for_status()
            token_data = response.json()
            token = token_data.get("access_token")
            expires_in = int(token_data.get("expires_in", 0))
            if not isinstance(token, str) or not token or expires_in <= 0:
                raise FedExTrackingError("FedEx OAuth response was incomplete")
        except FedExTrackingError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise FedExTrackingError(
                "FedEx authentication failed; check credentials and provider access"
            ) from exc
        self._access_token = token
        self._token_expires_at = datetime.now(UTC) + timedelta(seconds=max(0, expires_in - 60))
        return token

    async def track(self, tracking_number: str) -> FedExTrackingSnapshot:
        if not self.api_key.strip() or not self.secret_key.strip():
            raise FedExTrackingError("FedEx tracking is not configured")
        try:
            async with httpx.AsyncClient(timeout=15.0, transport=self.transport) as client:
                token = await self._get_access_token(client)
                response = await client.post(
                    f"{self.base_url}/track/v1/trackingnumbers",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "x-customer-transaction-id": "udpt-shipment-sync",
                    },
                    json={
                        "includeDetailedScans": True,
                        "trackingInfo": [
                            {"trackingNumberInfo": {"trackingNumber": tracking_number}}
                        ],
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except FedExTrackingError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise FedExTrackingError(
                "FedEx tracking request failed; retry after checking provider status"
            ) from exc
        return map_fedex_response(payload, tracking_number)
