"""SQLite persistence for hourly temperature forecasts.

Each poll inserts up to 72 rows. Repeated polls accumulate multiple rows per
(lat, lon, forecast_date, forecast_hour), each with its own retrieved_at and
predicted temperature — that growing set is the forecast variation we track.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable

from app.weather import ForecastRecord, normalize_coord

SCHEMA = """
CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lat TEXT NOT NULL,
    lon TEXT NOT NULL,
    forecast_date TEXT NOT NULL,
    forecast_hour INTEGER NOT NULL,
    valid_time TEXT NOT NULL,
    temperature REAL NOT NULL,
    temperature_unit TEXT NOT NULL,
    retrieved_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_forecasts_lookup
    ON forecasts (lat, lon, forecast_date, forecast_hour);
"""


def connect(db_path: str) -> sqlite3.Connection:
    """Open (creating parent dirs + schema as needed) a SQLite connection."""
    if db_path != ":memory:":
        parent = os.path.dirname(db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def insert_forecasts(
    conn: sqlite3.Connection,
    lat: str | float,
    lon: str | float,
    retrieved_at: str,
    records: Iterable[ForecastRecord],
) -> int:
    """Insert a batch of forecast records for a location. Returns row count."""
    lat_n, lon_n = normalize_coord(lat), normalize_coord(lon)
    rows = [
        (
            lat_n,
            lon_n,
            r.forecast_date,
            r.forecast_hour,
            r.valid_time,
            r.temperature,
            r.temperature_unit,
            retrieved_at,
        )
        for r in records
    ]
    conn.executemany(
        """
        INSERT INTO forecasts
            (lat, lon, forecast_date, forecast_hour, valid_time,
             temperature, temperature_unit, retrieved_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def query_extremes(
    conn: sqlite3.Connection,
    lat: str | float,
    lon: str | float,
    date: str,
    hour: int,
) -> dict | None:
    """Return the highest/lowest recorded forecast for a location/date/hour.

    Returns None when no forecasts have been recorded for that slot.
    """
    lat_n, lon_n = normalize_coord(lat), normalize_coord(lon)
    row = conn.execute(
        """
        SELECT MAX(temperature) AS highest,
               MIN(temperature) AS lowest,
               COUNT(*) AS samples,
               MAX(temperature_unit) AS unit
        FROM forecasts
        WHERE lat = ? AND lon = ? AND forecast_date = ? AND forecast_hour = ?
        """,
        (lat_n, lon_n, date, hour),
    ).fetchone()

    if row is None or row["samples"] == 0:
        return None
    return {
        "highest": row["highest"],
        "lowest": row["lowest"],
        "samples": row["samples"],
        "unit": row["unit"],
    }
