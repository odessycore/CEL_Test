# Weather Forecast Variation Tracker

A Dockerized Python service that tracks how the **hourly temperature forecast for a
location changes over time**, using the [weather.gov API](https://www.weather.gov/documentation/services-web-api).

On a configurable interval the app pulls the next 72 hours of hourly forecasts for a
configured location and stores every prediction. Because the *same* future hour is
re-forecast on each poll, the datastore accumulates multiple predictions per hour.
A query endpoint then returns the **highest and lowest temperature ever forecast**
for a given location, date and UTC hour.

## How it works

1. **Poller** (background task in the same process): every `poll_interval_minutes`,
   it calls `GET /points/{lat},{lon}` to discover the `forecastHourly` URL, fetches
   it, and stores the next 72 hourly temperature predictions in SQLite. It runs once
   immediately at startup so data is available right away.
2. **API**: a FastAPI endpoint returns the min/max recorded forecast for a slot.

```
weather.gov  ──poll every N min──▶  SQLite (/data/forecasts.db)  ──query──▶  /forecasts/extremes
```

## Project layout

```
app/
  main.py        FastAPI app, lifespan -> scheduler, query endpoint
  config.py      config.json loading + env overrides
  db.py          SQLite schema, insert + extremes query
  weather.py     weather.gov client + parsing/UTC normalization
  scheduler.py   background polling loop
config.json      location + poll interval
Dockerfile
docker-compose.yml
tests/           pytest suite (no network calls)
```

## Configuration

Edit `config.json`:

```json
{
  "location": { "lat": "39.7456", "lon": "-97.0892" },
  "poll_interval_minutes": 60
}
```

Any value can be overridden via environment variables (these take precedence):

| Variable | Meaning | Default |
|---|---|---|
| `LAT` | Latitude to track | `39.7456` |
| `LON` | Longitude to track | `-97.0892` |
| `POLL_INTERVAL_MINUTES` | Poll interval in minutes | `60` |
| `DB_PATH` | SQLite file path | `/data/forecasts.db` |
| `CONFIG_PATH` | Path to config file | `config.json` |

## Build & run with Docker

### Using docker compose (recommended)

```bash
docker compose up --build
```

This builds the image, persists the datastore in the `weather-data` volume, and
mounts `config.json` read-only so you can edit it without rebuilding.

### Using docker directly

```bash
docker build -t weather-tracker .
docker run -p 8000:8000 -v "$(pwd)/data:/data" weather-tracker
```

The API is then available at <http://localhost:8000> and interactive docs at
<http://localhost:8000/docs>.

> **Tip for a quick demo:** the forecast variation only appears after multiple
> polls. Set a short interval to accumulate data fast, e.g.
> `docker run -p 8000:8000 -e POLL_INTERVAL_MINUTES=1 -v "$(pwd)/data:/data" weather-tracker`.

## API

### `GET /forecasts/extremes`

Returns the highest and lowest recorded forecast for a location/date/hour.

| Query param | Type | Notes |
|---|---|---|
| `lat` | string | Latitude |
| `lon` | string | Longitude |
| `date` | string | UTC date, `YYYY-MM-DD` |
| `hour` | int | UTC hour of day, `0`–`23` |

Example:

```bash
curl "http://localhost:8000/forecasts/extremes?lat=39.7456&lon=-97.0892&date=2026-06-09&hour=14"
```

```json
{
  "location": { "lat": "39.7456", "lon": "-97.0892" },
  "date": "2026-06-09",
  "hour": 14,
  "highest": 78.0,
  "lowest": 71.0,
  "unit": "F",
  "samples": 5
}
```

- **404** if no forecast has been recorded for that slot yet.
- **422** if `hour` is outside 0–23 or `date` is malformed.

### `GET /health`

Liveness check → `{"status": "ok"}`.

## Running the tests

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

The tests mock all HTTP traffic (via `httpx.MockTransport`) and use an in-memory
SQLite database, so they make **no real network calls**.

## Assumptions

1. The endpoint's `date` and `hour` inputs are interpreted as **UTC**, and forecast
   valid times are converted to UTC before storage.
2. Latitude/longitude are **rounded to 4 decimal places** (weather.gov rejects
   higher precision). That normalized form is the storage/query key, so queries are
   matched at 4-decimal precision regardless of the precision supplied.
3. Only the **single configured location** is actively polled. The endpoint can query
   any location already present in the datastore.
4. **"Next 72 hours"** = the first 72 hourly periods returned by `forecastHourly` at
   the time of retrieval.
5. Temperature is stored in the unit weather.gov returns (**Fahrenheit** by default);
   the unit is recorded and returned with each response.
6. Extremes are computed across **all** recorded predictions (every retrieval time)
   for the requested location/date/hour.
7. The SQLite datastore is persisted via a **Docker volume** (`/data`) so data
   survives container restarts.
8. A descriptive **`User-Agent`** header is sent on every request (weather.gov
   requires one).
9. The API has **no authentication** (local/demo scope).
10. Forecast valid times are **truncated to the top of the hour**.
11. The poller and API run in a **single process/container**; a failed poll is logged
    and skipped so the loop survives transient API errors.
```
