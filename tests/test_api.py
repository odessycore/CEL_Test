import os

os.environ["DISABLE_SCHEDULER"] = "1"
os.environ["DB_PATH"] = ":memory:"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import connect, insert_forecasts  # noqa: E402
from app.main import create_app, get_db  # noqa: E402
from app.weather import ForecastRecord  # noqa: E402


def _rec(date, hour, temp):
    return ForecastRecord(date, hour, f"{date}T{hour:02d}:00:00+00:00", temp, "F")


def _client_with_data():
    conn = connect(":memory:")
    insert_forecasts(conn, "39.7456", "-97.0892", "2026-06-08T00:00:00+00:00", [_rec("2026-06-08", 14, 70.0)])
    insert_forecasts(conn, "39.7456", "-97.0892", "2026-06-08T01:00:00+00:00", [_rec("2026-06-08", 14, 78.0)])

    app = create_app()
    app.dependency_overrides[get_db] = lambda: conn
    return TestClient(app)


def test_extremes_happy_path():
    client = _client_with_data()
    resp = client.get(
        "/forecasts/extremes",
        params={"lat": "39.7456", "lon": "-97.0892", "date": "2026-06-08", "hour": 14},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["highest"] == 78.0
    assert body["lowest"] == 70.0
    assert body["samples"] == 2
    assert body["unit"] == "F"
    assert body["location"] == {"lat": "39.7456", "lon": "-97.0892"}


def test_extremes_not_found_returns_404():
    client = _client_with_data()
    resp = client.get(
        "/forecasts/extremes",
        params={"lat": "39.7456", "lon": "-97.0892", "date": "2026-06-08", "hour": 3},
    )
    assert resp.status_code == 404


def test_extremes_rejects_bad_hour():
    client = _client_with_data()
    resp = client.get(
        "/forecasts/extremes",
        params={"lat": "39.7456", "lon": "-97.0892", "date": "2026-06-08", "hour": 24},
    )
    assert resp.status_code == 422


def test_extremes_rejects_bad_date():
    client = _client_with_data()
    resp = client.get(
        "/forecasts/extremes",
        params={"lat": "39.7456", "lon": "-97.0892", "date": "not-a-date", "hour": 14},
    )
    assert resp.status_code == 422


def test_health():
    client = _client_with_data()
    assert client.get("/health").status_code == 200
