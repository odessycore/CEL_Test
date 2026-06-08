import json

from app.config import load_config


def test_load_config_reads_file(tmp_path):
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps({"location": {"lat": "39.7456", "lon": "-97.0892"}, "poll_interval_minutes": 30})
    )

    cfg = load_config(str(cfg_file), env={})

    assert cfg.lat == "39.7456"
    assert cfg.lon == "-97.0892"
    assert cfg.poll_interval_minutes == 30


def test_env_overrides_take_precedence(tmp_path):
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps({"location": {"lat": "39.7456", "lon": "-97.0892"}, "poll_interval_minutes": 60})
    )

    cfg = load_config(
        str(cfg_file),
        env={"LAT": "40.0", "LON": "-98.0", "POLL_INTERVAL_MINUTES": "5", "DB_PATH": "/tmp/x.db"},
    )

    assert cfg.lat == "40.0"
    assert cfg.lon == "-98.0"
    assert cfg.poll_interval_minutes == 5
    assert cfg.db_path == "/tmp/x.db"


def test_defaults_when_file_missing():
    cfg = load_config("/nonexistent/config.json", env={})

    assert cfg.poll_interval_minutes == 60
    assert cfg.db_path.endswith("forecasts.db")
