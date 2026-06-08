"""FastAPI application: query endpoint + in-process forecast poller."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import sqlite3
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

from app.config import load_config
from app.db import connect, query_extremes
from app.scheduler import run_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


class Location(BaseModel):
    lat: str
    lon: str


class ExtremesResponse(BaseModel):
    location: Location
    date: str
    hour: int
    highest: float
    lowest: float
    unit: str
    samples: int


def get_db(request: Request) -> sqlite3.Connection:
    """Dependency returning the app's shared SQLite connection."""
    return request.app.state.db


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = load_config()
    app.state.config = config
    app.state.db = connect(config.db_path)
    logger.info("Tracking location lat=%s lon=%s every %d min", config.lat, config.lon, config.poll_interval_minutes)

    stop_event = asyncio.Event()
    task = None
    if os.environ.get("DISABLE_SCHEDULER") != "1":
        task = asyncio.create_task(run_scheduler(app.state.db, config, stop_event))

    try:
        yield
    finally:
        stop_event.set()
        if task is not None:
            await task
        app.state.db.close()


def create_app() -> FastAPI:
    app = FastAPI(title="Weather Forecast Variation Tracker", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/forecasts/extremes", response_model=ExtremesResponse)
    def extremes(
        lat: str = Query(..., description="Latitude"),
        lon: str = Query(..., description="Longitude"),
        date: dt.date = Query(..., description="UTC date (YYYY-MM-DD)"),
        hour: int = Query(..., ge=0, le=23, description="UTC hour of day (0-23)"),
        db: sqlite3.Connection = Depends(get_db),
    ) -> ExtremesResponse:
        date_str = date.isoformat()
        result = query_extremes(db, lat, lon, date_str, hour)
        if result is None:
            raise HTTPException(
                status_code=404,
                detail=f"No forecasts recorded for ({lat}, {lon}) on {date_str} at hour {hour} UTC",
            )
        return ExtremesResponse(
            location=Location(lat=lat, lon=lon),
            date=date_str,
            hour=hour,
            **result,
        )

    return app


app = create_app()
