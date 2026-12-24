from __future__ import annotations

from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from server import create_app


def _sample_air_df(city: str = "Delhi, India", days: int = 25) -> pd.DataFrame:
  dates = pd.date_range("2026-11-01", periods=days * 24, freq="h")
  n = len(dates)
  return pd.DataFrame({
    "datetime": dates,
    "pm25": [45.0 + (i % 24) * 1.5 for i in range(n)],
    "pm10": [85.0 + (i % 24) * 2.0 for i in range(n)],
    "co": [650.0 + (i % 12) * 15.0 for i in range(n)],
    "no2": [32.0 + (i % 18) * 1.1 for i in range(n)],
    "o3": [42.0 + (i % 10) * 1.4 for i in range(n)],
    "us_aqi": [110.0 + (i % 24) * 1.8 for i in range(n)],
    "city": city,
    "lat": 28.6139,
    "lon": 77.2090,
    "source": "Open-Meteo",
  })


def test_atmos_index_and_health() -> None:
  client = TestClient(create_app())
  r = client.get("/")
  assert r.status_code == 200
  assert "ATMOS — Urban Air Quality Observatory" in r.text

  h = client.get("/api/health")
  assert h.status_code == 200
  assert any(c["name"] == "Delhi, India" for c in h.json()["cities"])


def test_atmos_observatory_forecast_and_export() -> None:
  client = TestClient(create_app())
  df = _sample_air_df(days=25)

  with patch("server.fetch_air_quality", return_value=df):
    obs = client.get("/api/observatory?city=Delhi%2C%20India&days=25")
    assert obs.status_code == 200
    data = obs.json()
    assert len(data["pollutants"]) == 5
    assert len(data["daily"]) == 25

    fc = client.get("/api/forecast?city=Delhi%2C%20India&days=25")
    assert fc.status_code == 200
    fc_data = fc.json()
    assert len(fc_data["leaderboard"]) == 3
    assert len(fc_data["horizons"]) == 3
    assert fc_data["horizons"][0]["label"] == "Tomorrow"

    exp = client.get("/api/export?city=Delhi%2C%20India&days=25&fmt=md")
    assert exp.status_code == 200
    assert "TimeSeriesSplit ML Benchmark" in exp.text
