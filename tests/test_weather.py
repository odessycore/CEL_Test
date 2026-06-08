from app.weather import normalize_coord, parse_hourly_periods


def test_normalize_coord_rounds_to_four_decimals():
    assert normalize_coord("39.74567890") == "39.7457"
    assert normalize_coord(-97.0892) == "-97.0892"
    assert normalize_coord("39.7") == "39.7000"


def _hourly_json(periods):
    return {"properties": {"periods": periods}}


def test_parse_hourly_periods_converts_starttime_to_utc():
    data = _hourly_json(
        [
            {
                "startTime": "2026-06-08T14:00:00-05:00",
                "temperature": 72,
                "temperatureUnit": "F",
            }
        ]
    )

    records = parse_hourly_periods(data)

    assert len(records) == 1
    r = records[0]
    # 14:00 at -05:00 == 19:00 UTC
    assert r.forecast_date == "2026-06-08"
    assert r.forecast_hour == 19
    assert r.valid_time == "2026-06-08T19:00:00+00:00"
    assert r.temperature == 72.0
    assert r.temperature_unit == "F"


def test_parse_hourly_periods_limits_to_72():
    periods = [
        {
            "startTime": f"2026-06-08T{h % 24:02d}:00:00+00:00",
            "temperature": h,
            "temperatureUnit": "F",
        }
        for h in range(100)
    ]

    records = parse_hourly_periods(_hourly_json(periods), limit=72)

    assert len(records) == 72


def test_parse_hourly_periods_truncates_to_top_of_hour():
    data = _hourly_json(
        [
            {
                "startTime": "2026-06-08T14:30:45+00:00",
                "temperature": 60,
                "temperatureUnit": "F",
            }
        ]
    )

    r = parse_hourly_periods(data)[0]

    assert r.forecast_hour == 14
    assert r.valid_time == "2026-06-08T14:00:00+00:00"
