from app.db import connect, insert_forecasts, query_extremes
from app.weather import ForecastRecord


def _rec(date, hour, temp):
    return ForecastRecord(
        forecast_date=date,
        forecast_hour=hour,
        valid_time=f"{date}T{hour:02d}:00:00+00:00",
        temperature=temp,
        temperature_unit="F",
    )


def test_query_extremes_returns_none_when_empty():
    conn = connect(":memory:")
    assert query_extremes(conn, "39.7456", "-97.0892", "2026-06-08", 14) is None


def test_query_extremes_returns_min_max_across_polls():
    conn = connect(":memory:")
    # Two separate polls predicting the same hour at different temps.
    insert_forecasts(conn, "39.7456", "-97.0892", "2026-06-08T00:00:00+00:00", [_rec("2026-06-08", 14, 70.0)])
    insert_forecasts(conn, "39.7456", "-97.0892", "2026-06-08T01:00:00+00:00", [_rec("2026-06-08", 14, 78.0)])
    insert_forecasts(conn, "39.7456", "-97.0892", "2026-06-08T02:00:00+00:00", [_rec("2026-06-08", 14, 73.0)])

    result = query_extremes(conn, "39.7456", "-97.0892", "2026-06-08", 14)

    assert result == {"highest": 78.0, "lowest": 70.0, "samples": 3, "unit": "F"}


def test_query_extremes_isolates_by_location_and_hour():
    conn = connect(":memory:")
    insert_forecasts(conn, "39.7456", "-97.0892", "2026-06-08T00:00:00+00:00", [_rec("2026-06-08", 14, 70.0)])
    # Different hour, different location -> must not bleed into the query.
    insert_forecasts(conn, "39.7456", "-97.0892", "2026-06-08T00:00:00+00:00", [_rec("2026-06-08", 15, 99.0)])
    insert_forecasts(conn, "40.0000", "-97.0000", "2026-06-08T00:00:00+00:00", [_rec("2026-06-08", 14, 10.0)])

    result = query_extremes(conn, "39.7456", "-97.0892", "2026-06-08", 14)

    assert result == {"highest": 70.0, "lowest": 70.0, "samples": 1, "unit": "F"}


def test_query_extremes_matches_unnormalized_coords():
    conn = connect(":memory:")
    insert_forecasts(conn, "39.74561", "-97.08921", "2026-06-08T00:00:00+00:00", [_rec("2026-06-08", 14, 70.0)])

    # Query with extra precision still matches via normalization.
    result = query_extremes(conn, "39.745609", "-97.089213", "2026-06-08", 14)

    assert result["samples"] == 1
