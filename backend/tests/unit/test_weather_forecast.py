import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[3]
OPERATION_SERVICE = ROOT / "backend/services/operation-service"
sys.path.insert(0, str(OPERATION_SERVICE))

from app.integrations.weather_forecast import OpenMeteoForecastClient


@pytest.mark.asyncio
async def test_open_meteo_returns_destination_forecast_and_explainable_severe_weather_risk():
    now = datetime(2026, 12, 1, 8, tzinfo=UTC)
    times = [(now + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:%M") for hour in range(5)]
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "timezone": "UTC",
                "hourly": {
                    "time": times,
                    "weather_code": [1, 2, 95, 3, 0],
                    "precipitation_probability": [0, 20, 90, 0, 0],
                    "precipitation": [0, 0.2, 8.0, 0, 0],
                    "wind_speed_10m": [5, 10, 30, 8, 4],
                    "wind_gusts_10m": [8, 15, 75, 12, 7],
                },
            },
        )

    client = OpenMeteoForecastClient(transport=httpx.MockTransport(handler))
    result = await client.assess_destination(
        latitude=1.3,
        longitude=103.8,
        target_at=now + timedelta(hours=2, minutes=10),
        target_source="CARRIER_ETA",
        now=now,
    )

    assert result.risk_level == "SEVERE"
    assert result.weather_code == 95
    assert result.precipitation_mm == 8.0
    assert result.wind_gusts_kmh == 75.0
    assert result.target_source == "CARRIER_ETA"
    assert "Thunderstorm" in result.risk_reasons[0]
    assert requests[0].url.host == "api.open-meteo.com"
    assert requests[0].url.params["timezone"] == "UTC"
    assert requests[0].url.params["forecast_days"] == "16"


@pytest.mark.asyncio
async def test_open_meteo_does_not_call_provider_outside_forecast_window():
    calls = 0

    async def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500)

    now = datetime(2026, 12, 1, tzinfo=UTC)
    client = OpenMeteoForecastClient(transport=httpx.MockTransport(handler))
    result = await client.assess_destination(
        latitude=1.3,
        longitude=103.8,
        target_at=now + timedelta(days=20),
        target_source="PLANNED_ARRIVAL",
        now=now,
    )

    assert result.risk_level == "UNKNOWN"
    assert "16-day" in result.risk_reasons[0]
    assert calls == 0


@pytest.mark.asyncio
async def test_open_meteo_provider_failures_are_reported_as_unavailable():
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": True})

    now = datetime(2026, 12, 1, 8, tzinfo=UTC)
    client = OpenMeteoForecastClient(transport=httpx.MockTransport(handler))

    from app.integrations.weather_forecast import WeatherForecastError

    with pytest.raises(WeatherForecastError, match="unavailable"):
        await client.assess_destination(
            latitude=1.3,
            longitude=103.8,
            target_at=now + timedelta(hours=1),
            target_source="PLANNED_ARRIVAL",
            now=now,
        )


def test_weather_thresholds_distinguish_low_elevated_and_severe_conditions():
    from app.integrations.weather_forecast import classify_weather_risk

    assert (
        classify_weather_risk(
            weather_code=1,
            precipitation_probability_pct=5,
            precipitation_mm=0,
            wind_gusts_kmh=12,
        )[0]
        == "LOW"
    )
    assert (
        classify_weather_risk(
            weather_code=61,
            precipitation_probability_pct=80,
            precipitation_mm=7,
            wind_gusts_kmh=25,
        )[0]
        == "ELEVATED"
    )
    assert (
        classify_weather_risk(
            weather_code=1,
            precipitation_probability_pct=0,
            precipitation_mm=0,
            wind_gusts_kmh=73,
        )[0]
        == "SEVERE"
    )
    assert classify_weather_risk(
        weather_code=None,
        precipitation_probability_pct=None,
        precipitation_mm=None,
        wind_gusts_kmh=None,
    ) == ("UNKNOWN", ["No usable hourly weather values are available for this sample"])
