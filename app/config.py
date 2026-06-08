"""Application configuration: a JSON file with environment-variable overrides."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_DB_PATH = "/data/forecasts.db"
DEFAULT_POLL_INTERVAL_MINUTES = 60
DEFAULT_LAT = "39.7456"
DEFAULT_LON = "-97.0892"


@dataclass(frozen=True)
class Config:
    lat: str
    lon: str
    poll_interval_minutes: int
    db_path: str


def load_config(path: str | None = None, env: dict | None = None) -> Config:
    """Load config from JSON, then apply environment-variable overrides.

    Env overrides: LAT, LON, POLL_INTERVAL_MINUTES, DB_PATH, CONFIG_PATH.
    """
    env = os.environ if env is None else env
    path = path or env.get("CONFIG_PATH", DEFAULT_CONFIG_PATH)

    data: dict = {}
    try:
        with open(path) as fh:
            data = json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}

    location = data.get("location", {})
    lat = env.get("LAT", location.get("lat", DEFAULT_LAT))
    lon = env.get("LON", location.get("lon", DEFAULT_LON))
    interval = int(
        env.get("POLL_INTERVAL_MINUTES", data.get("poll_interval_minutes", DEFAULT_POLL_INTERVAL_MINUTES))
    )
    db_path = env.get("DB_PATH", data.get("db_path", DEFAULT_DB_PATH))

    return Config(lat=lat, lon=lon, poll_interval_minutes=interval, db_path=db_path)
