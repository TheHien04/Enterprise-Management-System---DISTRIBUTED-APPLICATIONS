"""Destination-point weather context from Open-Meteo; never presented as ETA prediction."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx

WEATHER_API_URL = "https://api.open-meteo.com/v1/forecast"
ForecastRisk = Literal["LOW", "ELEVATED", "SEVERE", "UNKNOWN"]


class WeatherForecastError(Exception):
    """The external forecast service did not return a usable forecast."""


@dataclass(frozen=True)
class WeatherRiskSnapshot:
    provider: str
    forecast_target_at: datetime
    target_source: str
    sampled_at: datetime | None
    weather_code: int | None
    precipitation_probability_pct: float | None
    precipitation_mm: float | None
    wind_speed_kmh: float | None
    wind_gusts_kmh: float | None
    risk_level: ForecastRisk
    risk_reasons: list[str]
    scope_note: str


def classify_weather_risk(
    *,
    weather_code: int | None,
    precipitation_probability_pct: float | None,
    precipitation_mm: float | None,
    wind_gusts_kmh: float | None,
) -> tuple[ForecastRisk, list[str]]:
    if all(
        value is None
        for value in (
            weather_code,
            precipitation_probability_pct,
            precipitation_mm,
            wind_gusts_kmh,
        )
    ):
        return "UNKNOWN", ["No usable hourly weather values are available for this sample"]

    severe_reasons: list[str] = []
    elevated_reasons: list[str] = []
    if weather_code in {95, 96, 99}:
        severe_reasons.append("Thunderstorm forecast near the destination")
    if precipitation_mm is not None and precipitation_mm >= 25:
        severe_reasons.append("Heavy precipitation forecast near the destination")
    if wind_gusts_kmh is not None and wind_gusts_kmh >= 70:
        severe_reasons.append("Very strong wind gusts forecast near the destination")
    if weather_code in {65, 67, 75, 82}:
        elevated_reasons.append("Severe precipitation or snow code forecast near the destination")
    if (
        precipitation_probability_pct is not None
        and precipitation_probability_pct >= 70
        and precipitation_mm is not None
        and precipitation_mm >= 5
    ):
        elevated_reasons.append("High probability of operationally significant precipitation")
    if wind_gusts_kmh is not None and wind_gusts_kmh >= 50:
        elevated_reasons.append("Strong wind gusts forecast near the destination")

    if severe_reasons:
        return "SEVERE", severe_reasons
    if elevated_reasons:
        return "ELEVATED", elevated_reasons
    return "LOW", ["Configured weather thresholds were not triggered"]


def _parse_provider_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        # The request fixes the provider timezone to UTC.
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


class OpenMeteoForecastClient:
    """Read-only hourly forecast client; coordinates are the only shipment data sent."""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None):
        self.transport = transport

    async def assess_destination(
        self,
        *,
        latitude: float,
        longitude: float,
        target_at: datetime,
        target_source: str,
        now: datetime | None = None,
    ) -> WeatherRiskSnapshot:
        current_time = now or datetime.now(UTC)
        if target_at.tzinfo is None or target_at.utcoffset() is None:
            raise ValueError("Forecast target must have a timezone")
        target_utc = target_at.astimezone(UTC)
        if target_utc < current_time - timedelta(hours=1) or target_utc > current_time + timedelta(
            days=16
        ):
            return WeatherRiskSnapshot(
                provider="OPEN_METEO",
                forecast_target_at=target_utc,
                target_source=target_source,
                sampled_at=None,
                weather_code=None,
                precipitation_probability_pct=None,
                precipitation_mm=None,
                wind_speed_kmh=None,
                wind_gusts_kmh=None,
                risk_level="UNKNOWN",
                risk_reasons=["Target time is outside the available 16-day hourly forecast window"],
                scope_note="Destination point only; this is not a route-wide disruption model or ETA prediction.",
            )

        params = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "weather_code,precipitation_probability,precipitation,wind_speed_10m,wind_gusts_10m",
            "forecast_days": 16,
            "timezone": "UTC",
            "wind_speed_unit": "kmh",
            "precipitation_unit": "mm",
            "timeformat": "iso8601",
        }
        try:
            async with httpx.AsyncClient(
                timeout=6.0,
                follow_redirects=False,
                trust_env=False,
                transport=self.transport,
            ) as client:
                response = await client.get(WEATHER_API_URL, params=params)
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WeatherForecastError("Destination weather forecast is unavailable") from exc
        if not isinstance(data, dict):
            raise WeatherForecastError("Weather provider returned an invalid response")

        hourly = data.get("hourly")
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
            raise WeatherForecastError("Weather provider response has no hourly forecast")
        times = [(_parse_provider_time(item), index) for index, item in enumerate(hourly["time"])]
        valid_times = [(value, index) for value, index in times if value is not None]
        if not valid_times:
            return WeatherRiskSnapshot(
                provider="OPEN_METEO",
                forecast_target_at=target_utc,
                target_source=target_source,
                sampled_at=None,
                weather_code=None,
                precipitation_probability_pct=None,
                precipitation_mm=None,
                wind_speed_kmh=None,
                wind_gusts_kmh=None,
                risk_level="UNKNOWN",
                risk_reasons=["No hourly forecast sample is available for the target time"],
                scope_note="Destination point only; this is not a route-wide disruption model or ETA prediction.",
            )
        sampled_at, sample_index = min(valid_times, key=lambda pair: abs(pair[0] - target_utc))
        if abs(sampled_at - target_utc) > timedelta(minutes=31):
            raise WeatherForecastError(
                "Weather provider has no forecast sample close to the requested time"
            )

        def sample(name: str) -> float | None:
            values = hourly.get(name)
            if not isinstance(values, list) or sample_index >= len(values):
                return None
            value = values[sample_index]
            return float(value) if isinstance(value, (int, float)) else None

        code_value = sample("weather_code")
        code = int(code_value) if code_value is not None else None
        probability = sample("precipitation_probability")
        precipitation = sample("precipitation")
        wind = sample("wind_speed_10m")
        gusts = sample("wind_gusts_10m")
        risk_level, reasons = classify_weather_risk(
            weather_code=code,
            precipitation_probability_pct=probability,
            precipitation_mm=precipitation,
            wind_gusts_kmh=gusts,
        )
        return WeatherRiskSnapshot(
            provider="OPEN_METEO",
            forecast_target_at=target_utc,
            target_source=target_source,
            sampled_at=sampled_at,
            weather_code=code,
            precipitation_probability_pct=probability,
            precipitation_mm=precipitation,
            wind_speed_kmh=wind,
            wind_gusts_kmh=gusts,
            risk_level=risk_level,
            risk_reasons=reasons,
            scope_note="Destination point only; this is not a route-wide disruption model or ETA prediction.",
        )
