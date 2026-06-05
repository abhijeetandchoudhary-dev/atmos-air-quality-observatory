"""Fetch real air quality data from Open-Meteo and OpenAQ APIs."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

from src.cities import CITIES

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"
OPEN_METEO_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
OPENAQ_URL = "https://api.openaq.org/v3/measurements"


def _cache_path(city: str, days: int) -> Path:
  safe = city.replace(",", "").replace(" ", "_").lower()
  return CACHE_DIR / f"{safe}_{days}d.csv"


def fetch_open_meteo(city: str, days: int = 30) -> pd.DataFrame:
  """Fetch hourly air quality from Open-Meteo (free, no API key)."""
  meta = CITIES[city]
  end = datetime.utcnow().date()
  start = end - timedelta(days=days)

  params = {
    "latitude": meta["lat"],
    "longitude": meta["lon"],
    "hourly": [
      "pm10",
      "pm2_5",
      "carbon_monoxide",
      "nitrogen_dioxide",
      "ozone",
      "us_aqi",
    ],
    "start_date": start.isoformat(),
    "end_date": end.isoformat(),
    "timezone": "auto",
  }

  resp = requests.get(OPEN_METEO_URL, params=params, timeout=30)
  resp.raise_for_status()
  data = resp.json()["hourly"]

  df = pd.DataFrame(
    {
      "datetime": pd.to_datetime(data["time"]),
      "pm25": data["pm2_5"],
      "pm10": data["pm10"],
      "co": data["carbon_monoxide"],
      "no2": data["nitrogen_dioxide"],
      "o3": data["ozone"],
      "us_aqi": data["us_aqi"],
    }
  )
  df["city"] = city
  df["lat"] = meta["lat"]
  df["lon"] = meta["lon"]
  df["source"] = "Open-Meteo"
  return df


def fetch_openaq(city: str, days: int = 30, api_key: str | None = None) -> pd.DataFrame:
  """Fetch measurements from OpenAQ v3 (requires free API key)."""
  key = api_key or os.environ.get("OPENAQ_API_KEY")
  if not key:
    raise ValueError("OpenAQ API key required. Register free at https://explore.openaq.org/")

  meta = CITIES[city]
  end = datetime.utcnow()
  start = end - timedelta(days=days)

  headers = {"X-API-Key": key}
  params = {
    "coordinates": f"{meta['lat']},{meta['lon']}",
    "radius": 25000,
    "date_from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
    "date_to": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
    "limit": 10000,
  }

  resp = requests.get(OPENAQ_URL, headers=headers, params=params, timeout=30)
  resp.raise_for_status()
  results = resp.json().get("results", [])

  if not results:
    return pd.DataFrame()

  rows = []
  for m in results:
    param = m.get("parameter", {}).get("name", "")
    value = m.get("value")
    dt = m.get("datetime", {}).get("utc")
    if not dt or value is None:
      continue
    rows.append({"datetime": dt, "parameter": param, "value": value})

  raw = pd.DataFrame(rows)
  if raw.empty:
    return raw

  raw["datetime"] = pd.to_datetime(raw["datetime"])
  pivot = raw.pivot_table(index="datetime", columns="parameter", values="value", aggfunc="mean")
  pivot = pivot.reset_index()

  col_map = {"pm25": "pm25", "pm2.5": "pm25", "pm10": "pm10", "o3": "o3", "co": "co", "no2": "no2"}
  df = pd.DataFrame({"datetime": pivot["datetime"]})
  for src, dst in col_map.items():
    if src in pivot.columns:
      df[dst] = pivot[src]

  df["city"] = city
  df["lat"] = meta["lat"]
  df["lon"] = meta["lon"]
  df["source"] = "OpenAQ"
  return df


def fetch_air_quality(
  city: str,
  days: int = 30,
  source: str = "open_meteo",
  api_key: str | None = None,
  use_cache: bool = True,
) -> pd.DataFrame:
  """Fetch air quality data with optional disk cache."""
  CACHE_DIR.mkdir(parents=True, exist_ok=True)
  cache = _cache_path(city, days)

  if use_cache and cache.exists():
    age_hours = (datetime.now().timestamp() - cache.stat().st_mtime) / 3600
    if age_hours < 6:
      return pd.read_csv(cache, parse_dates=["datetime"])

  if source == "openaq":
    df = fetch_openaq(city, days, api_key)
  else:
    df = fetch_open_meteo(city, days)

  if not df.empty:
    df.to_csv(cache, index=False)
  return df


def fetch_multi_city(cities: list[str], days: int = 7) -> pd.DataFrame:
  """Fetch latest daily averages for multiple cities (for map view)."""
  frames = []
  for city in cities:
    try:
      df = fetch_air_quality(city, days=days, use_cache=True)
      if not df.empty:
        frames.append(df)
    except requests.RequestException:
      continue
  return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
