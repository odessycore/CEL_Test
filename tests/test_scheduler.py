import asyncio
import json

import httpx

from app.db import connect, query_extremes
from app.scheduler import poll_once

POINTS_RESPONSE = {
    "properties": {"forecastHourly": "https://api.weather.gov/gridpoints/TOP/31,80/forecast/hourly"}
}

HOURLY_RESPONSE = {
    "properties": {
        "periods": [
            {"startTime": "2026-06-08T14:00:00+00:00", "temperature": 72, "temperatureUnit": "F"},
            {"startTime": "2026-06-08T15:00:00+00:00", "temperature": 74, "temperatureUnit": "F"},
        ]
    }
}


def _mock_client():
    def handler(request):
        if "/points/" in request.url.path:
            return httpx.Response(200, json=POINTS_RESPONSE)
        if "hourly" in str(request.url):
            return httpx.Response(200, json=HOURLY_RESPONSE)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    return httpx.AsyncClient(transport=transport, headers={"User-Agent": "test"})


def test_poll_once_fetches_and_stores():
    conn = connect(":memory:")

    async def run():
        async with _mock_client() as client:
            return await poll_once(client, conn, "39.7456", "-97.0892", now=lambda: "2026-06-08T13:00:00+00:00")

    count = asyncio.run(run())

    assert count == 2
    result = query_extremes(conn, "39.7456", "-97.0892", "2026-06-08", 14)
    assert result == {"highest": 72.0, "lowest": 72.0, "samples": 1, "unit": "F"}


def test_poll_once_accumulates_variation_across_calls():
    conn = connect(":memory:")

    async def run():
        async with _mock_client() as client:
            await poll_once(client, conn, "39.7456", "-97.0892", now=lambda: "2026-06-08T13:00:00+00:00")
        # Second poll predicts a warmer 14:00.
        warmer = json.loads(json.dumps(HOURLY_RESPONSE))
        warmer["properties"]["periods"][0]["temperature"] = 80

        def handler(request):
            if "/points/" in request.url.path:
                return httpx.Response(200, json=POINTS_RESPONSE)
            return httpx.Response(200, json=warmer)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await poll_once(client, conn, "39.7456", "-97.0892", now=lambda: "2026-06-08T14:00:00+00:00")

    asyncio.run(run())

    result = query_extremes(conn, "39.7456", "-97.0892", "2026-06-08", 14)
    assert result == {"highest": 80.0, "lowest": 72.0, "samples": 2, "unit": "F"}
