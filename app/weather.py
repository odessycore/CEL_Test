"""Client and parsing helpers for the weather.gov forecast API.

Flow: GET /points/{lat},{lon} -> properties.forecastHourly -> GET that URL ->
properties.periods[]. Each hourly period carries a startTime (ISO8601 with a
UTC offset), a temperature and a temperatureUnit.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

logger = logging.getLogger(__name__)

POINTS_URL = "https://api.weather.gov/points/{lat},{lon}"

# weather.gov requires a descriptive User-Agent on every request.
DEFAULT_USER_AGENT = "weather-forecast-tracker (contact: admin@example.com)"

# Number of hourly forecasts to keep per poll ("next 72 hours").
DEFAULT_LIMIT = 72


@dataclass(frozen=True)
class ForecastRecord:
    """A single hourly temperature prediction, normalized to UTC."""

    forecast_date: str  # YYYY-MM-DD (UTC)
    forecast_hour: int  # 0-23 (UTC)
    valid_time: str  # ISO8601 UTC, truncated to the top of the hour
    temperature: float
    temperature_unit: str


def normalize_coord(value: str | float) -> str:
    """Round a latitude/longitude to 4 decimal places.

    weather.gov rejects coordinates with more than 4 decimals. Using a single
    normalized string form as the storage/query key guarantees that a polled
    location and a later query for the same place match exactly.
    """
    return f"{float(value):.4f}"


def parse_hourly_periods(hourly_json: dict, limit: int = DEFAULT_LIMIT) -> list[ForecastRecord]:
    """Convert a forecastHourly payload into normalized ForecastRecords.

    Each period's startTime is converted to UTC and truncated to the top of the
    hour; the date and hour are derived from that UTC value.
    """
    periods = hourly_json.get("properties", {}).get("periods", [])
    records: list[ForecastRecord] = []
    for period in periods[:limit]:
        start = datetime.fromisoformat(period["startTime"]).astimezone(timezone.utc)
        start = start.replace(minute=0, second=0, microsecond=0)
        records.append(
            ForecastRecord(
                forecast_date=start.strftime("%Y-%m-%d"),
                forecast_hour=start.hour,
                valid_time=start.isoformat(),
                temperature=float(period["temperature"]),
                temperature_unit=period["temperatureUnit"],
            )
        )
    return records


async def _get_json(client: httpx.AsyncClient, url: str, *, retries: int = 3) -> dict:
    """GET a URL returning JSON, retrying transient 5xx/429 responses."""
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            response = await client.get(url)
            if response.status_code in (429, 500, 502, 503, 504):
                response.raise_for_status()
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            if exc.response.status_code not in (429, 500, 502, 503, 504):
                raise
            logger.warning("Transient error from %s (attempt %d): %s", url, attempt + 1, exc)
            await asyncio.sleep(2 ** attempt)
        except httpx.HTTPError as exc:
            last_exc = exc
            logger.warning("Request error from %s (attempt %d): %s", url, attempt + 1, exc)
            await asyncio.sleep(2 ** attempt)
    assert last_exc is not None
    raise last_exc


async def fetch_hourly_forecast(
    client: httpx.AsyncClient, lat: str | float, lon: str | float, limit: int = DEFAULT_LIMIT
) -> list[ForecastRecord]:
    """Fetch and parse the next `limit` hourly forecasts for a location."""
    lat_n, lon_n = normalize_coord(lat), normalize_coord(lon)
    points = await _get_json(client, POINTS_URL.format(lat=lat_n, lon=lon_n))
    hourly_url = points["properties"]["forecastHourly"]
    hourly = await _get_json(client, hourly_url)
    return parse_hourly_periods(hourly, limit=limit)
