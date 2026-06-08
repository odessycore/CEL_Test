"""Background polling loop that periodically records forecasts."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import Callable
from datetime import datetime, timezone

import httpx

from app.config import Config
from app.db import insert_forecasts
from app.weather import DEFAULT_USER_AGENT, fetch_hourly_forecast

logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def poll_once(
    client: httpx.AsyncClient,
    conn: sqlite3.Connection,
    lat: str | float,
    lon: str | float,
    now: Callable[[], str] = _utc_now_iso,
) -> int:
    """Fetch the current forecast and store it. Returns rows inserted."""
    records = await fetch_hourly_forecast(client, lat, lon)
    retrieved_at = now()
    count = insert_forecasts(conn, lat, lon, retrieved_at, records)
    logger.info("Stored %d forecast rows for (%s, %s) at %s", count, lat, lon, retrieved_at)
    return count


async def run_scheduler(conn: sqlite3.Connection, config: Config, stop_event: asyncio.Event) -> None:
    """Poll immediately, then repeat every poll_interval_minutes until stopped.

    A failed poll is logged and skipped so the loop survives transient errors.
    """
    interval_seconds = config.poll_interval_minutes * 60
    headers = {"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/geo+json"}
    async with httpx.AsyncClient(headers=headers, timeout=30.0) as client:
        while not stop_event.is_set():
            try:
                await poll_once(client, conn, config.lat, config.lon)
            except Exception:  # noqa: BLE001 - loop must survive any poll failure
                logger.exception("Forecast poll failed; will retry next interval")
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            except asyncio.TimeoutError:
                pass
