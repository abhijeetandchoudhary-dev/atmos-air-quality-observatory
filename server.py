"""FastAPI backend for ATMOS — Polar Meteorological Air Quality Observatory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from src.analyzer import (
  hourly_pattern,
  peak_pollution_hours,
  pollutant_correlation,
  rolling_trend,
  weekly_pattern,
)
from src.aqi import aqi_category
from src.cities import CITIES
from src.data_fetcher import CACHE_DIR, fetch_air_quality, fetch_multi_city
from src.data_processor import clean_data, daily_aggregate, summary_stats
from src.ml_model import benchmark_and_forecast

PROJECT_DIR = Path(__file__).resolve().parent
STATIC_DIR = PROJECT_DIR / "static"


def _to_native(obj: Any) -> Any:
  """Recursively convert numpy/pandas scalars into JSON-serializable Python primitives."""
  if isinstance(obj, dict):
    return {str(k): _to_native(v) for k, v in obj.items()}
  if isinstance(obj, (list, tuple)):
    return [_to_native(v) for v in obj]
  if isinstance(obj, np.integer):
    return int(obj)
  if isinstance(obj, np.floating):
    val = float(obj)
    return None if np.isnan(val) else val
  if isinstance(obj, np.bool_):
    return bool(obj)
  if isinstance(obj, pd.Timestamp):
    return obj.isoformat()
  return obj


def _health_advisory(aqi: float | None) -> dict[str, str]:
  if aqi is None:
    return {"level": "Unknown", "advice": "Insufficient atmospheric telemetry."}
  if aqi <= 50:
    return {"level": "Good", "advice": "Clean ambient air. Outdoor exercise and natural ventilation are ideal."}
  if aqi <= 100:
    return {"level": "Moderate", "advice": "Acceptable air quality; unusually sensitive individuals should limit prolonged exertion."}
  if aqi <= 150:
    return {"level": "Sensitive", "advice": "Sensitive groups (asthma, children, elderly) should reduce sustained outdoor activity."}
  if aqi <= 200:
    return {"level": "Unhealthy", "advice": "Everyone may begin experiencing respiratory effects; wear N95 outdoors and keep windows closed."}
  if aqi <= 300:
    return {"level": "Very Unhealthy", "advice": "Health alert: avoid outdoor exertion and run HEPA air purification indoors."}
  return {"level": "Hazardous", "advice": "Emergency conditions: remain indoors with filtered air and avoid all outdoor exposure."}


def create_app() -> FastAPI:
  app = FastAPI(title="ATMOS — Boreal Air Quality Observatory", version="2.0.0")

  if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

  @app.get("/")
  def index() -> FileResponse:
    idx = STATIC_DIR / "index.html"
    if not idx.exists():
      raise HTTPException(status_code=404, detail="Frontend assets not found")
    return FileResponse(str(idx))

  @app.get("/api/health")
  def health() -> dict[str, Any]:
    cache_files = list(CACHE_DIR.glob("*.csv")) if CACHE_DIR.exists() else []
    return {
      "status": "online",
      "source": "Open-Meteo Air Quality API",
      "cities": [{"name": k, **v} for k, v in CITIES.items()],
      "cached_datasets": len(cache_files),
    }

  @app.get("/api/observatory")
  def observatory(
    city: str = Query(default="Delhi, India"),
    days: int = Query(default=30, ge=7, le=90),
    source: str = Query(default="open_meteo"),
    api_key: str = Query(default=""),
  ) -> dict[str, Any]:
    if city not in CITIES:
      raise HTTPException(status_code=404, detail=f"Unknown city: {city}")
    try:
      raw = fetch_air_quality(city, days=days, source=source, api_key=api_key or None)
    except Exception as exc:
      raise HTTPException(status_code=502, detail=str(exc)) from exc

    df = clean_data(raw)
    if df.empty:
      raise HTTPException(status_code=404, detail="No telemetry returned for selected station.")

    daily = rolling_trend(daily_aggregate(df))
    stats = summary_stats(df)
    hourly = hourly_pattern(df)
    weekly = weekly_pattern(df)
    corr = pollutant_correlation(df)
    peaks = peak_pollution_hours(df)

    # 24h sparklines for 5 pollutants
    tail24 = df.tail(24)
    latest = df.iloc[-1]
    pollutants = []
    specs = [
      ("pm25", "PM2.5", "µg/m³", 15.0, 55.4, "Fine Particulate Matter"),
      ("pm10", "PM10", "µg/m³", 45.0, 154.0, "Coarse Inhalable Dust"),
      ("no2", "NO₂", "µg/m³", 25.0, 100.0, "Nitrogen Dioxide"),
      ("o3", "O₃", "µg/m³", 100.0, 160.0, "Ground-Level Ozone"),
      ("co", "CO", "µg/m³", 4000.0, 10000.0, "Carbon Monoxide"),
    ]
    for key, label, unit, who_ref, high_ref, full_name in specs:
      val = float(latest[key]) if key in latest and pd.notna(latest[key]) else 0.0
      series = [round(float(v), 2) if pd.notna(v) else 0.0 for v in tail24[key].tolist()] if key in tail24 else []
      ratio = min(100, round((val / high_ref) * 100)) if high_ref > 0 else 0
      sev = "GOOD" if val <= who_ref else ("ELEV" if val <= high_ref else "HIGH")
      pollutants.append({
        "key": key,
        "label": label,
        "full_name": full_name,
        "value": round(val, 1),
        "unit": unit,
        "who_ref": who_ref,
        "pct": ratio,
        "severity": sev,
        "sparkline": series,
      })

    # 7-day trend delta %
    trend_pct = 0.0
    if len(daily) >= 14:
      rec = float(daily["aqi"].iloc[-7:].mean())
      pri = float(daily["aqi"].iloc[-14:-7].mean())
      if pri > 0:
        trend_pct = round(((rec - pri) / pri) * 100, 1)

    return _to_native({
      "city": city,
      "meta": CITIES[city],
      "days": days,
      "source": str(df["source"].iloc[0]) if "source" in df else "Open-Meteo",
      "stats": {**stats, "trend_pct": trend_pct},
      "advisory": _health_advisory(stats.get("current_aqi")),
      "pollutants": pollutants,
      "daily": [
        {
          "date": pd.to_datetime(r["date"]).strftime("%Y-%m-%d"),
          "aqi": round(float(r["aqi"]), 1),
          "aqi_rolling": round(float(r["aqi_rolling"]), 1),
          "pm25": round(float(r["pm25"]), 1) if pd.notna(r["pm25"]) else 0.0,
          "pm10": round(float(r["pm10"]), 1) if pd.notna(r["pm10"]) else 0.0,
          "no2": round(float(r["no2"]), 1) if pd.notna(r["no2"]) else 0.0,
          "o3": round(float(r["o3"]), 1) if pd.notna(r["o3"]) else 0.0,
        }
        for _, r in daily.iterrows()
      ],
      "hourly_pattern": [
        {"hour": int(r["hour"]), "aqi": round(float(r["aqi"]), 1), "pm25": round(float(r["pm25"]), 1)}
        for _, r in hourly.iterrows()
      ],
      "weekly_pattern": [
        {"day": str(r["day_of_week"])[:3], "aqi": round(float(r["aqi"]), 1)}
        for _, r in weekly.iterrows()
      ],
      "correlation": {
        "labels": list(corr.columns),
        "matrix": [[round(float(v), 2) for v in row] for row in corr.values],
      }
      if not corr.empty
      else {"labels": [], "matrix": []},
      "peaks": peaks,
      "recent_rows": [
        {
          "datetime": pd.to_datetime(r["datetime"]).strftime("%Y-%m-%d %H:%M"),
          "pm25": round(float(r["pm25"]), 1) if pd.notna(r.get("pm25")) else None,
          "pm10": round(float(r["pm10"]), 1) if pd.notna(r.get("pm10")) else None,
          "no2": round(float(r["no2"]), 1) if pd.notna(r.get("no2")) else None,
          "o3": round(float(r["o3"]), 1) if pd.notna(r.get("o3")) else None,
          "aqi": round(float(r["aqi"]), 1) if pd.notna(r.get("aqi")) else None,
          "category": str(r.get("aqi_category", "")),
        }
        for _, r in df.tail(36).iloc[::-1].iterrows()
      ],
    })

  @app.get("/api/forecast")
  def forecast(
    city: str = Query(default="Delhi, India"),
    days: int = Query(default=60, ge=15, le=90),
  ) -> dict[str, Any]:
    if city not in CITIES:
      raise HTTPException(status_code=404, detail=f"Unknown city: {city}")
    try:
      df = clean_data(fetch_air_quality(city, days=days, source="open_meteo"))
      daily = daily_aggregate(df)
      res = benchmark_and_forecast(daily, horizon=3)
      return _to_native({"city": city, "days": days, **res})
    except Exception as exc:
      raise HTTPException(status_code=500, detail=str(exc)) from exc

  @app.get("/api/stations")
  def stations() -> dict[str, Any]:
    city_names = list(CITIES.keys())
    raw = fetch_multi_city(city_names, days=7)
    df = clean_data(raw)
    items = []
    for name, meta in CITIES.items():
      sub = df[df["city"] == name] if not df.empty and "city" in df else pd.DataFrame()
      if sub.empty:
        continue
      latest = sub.iloc[-1]
      aqi_val = round(float(latest["aqi"]), 1) if pd.notna(latest.get("aqi")) else None
      items.append({
        "city": name,
        "lat": meta["lat"],
        "lon": meta["lon"],
        "country": meta["country"],
        "cpcb": meta["cpcb"],
        "aqi": aqi_val,
        "avg_7d": round(float(sub["aqi"].mean()), 1),
        "pm25": round(float(latest["pm25"]), 1) if pd.notna(latest.get("pm25")) else 0.0,
        "category": aqi_category(aqi_val) if aqi_val is not None else "Unknown",
      })
    items.sort(key=lambda x: x["aqi"] or 0, reverse=True)
    return _to_native({"stations": items})

  @app.get("/api/export")
  def export_data(
    city: str = Query(default="Delhi, India"),
    days: int = Query(default=30, ge=7, le=90),
    fmt: str = Query(default="md"),
  ) -> PlainTextResponse:
    if city not in CITIES:
      raise HTTPException(status_code=404, detail=f"Unknown city: {city}")
    df = clean_data(fetch_air_quality(city, days=days, source="open_meteo"))
    safe = city.replace(",", "").replace(" ", "_").lower()
    if fmt == "csv":
      csv_str = df.to_csv(index=False)
      return PlainTextResponse(
        content=csv_str,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="atmos_{safe}_{days}d.csv"'},
      )

    daily = daily_aggregate(df)
    stats = summary_stats(df)
    fc = benchmark_and_forecast(daily, horizon=3) if len(daily) >= 12 else None
    lines = [
      f"# ATMOS Air Quality & ML Forecast Report — {city}",
      "",
      f"- **Window:** Last {days} days ({stats.get('data_points', 0)} hourly samples)",
      f"- **Current US EPA AQI:** {stats.get('current_aqi')} ({stats.get('current_category')})",
      f"- **Current PM2.5:** {stats.get('current_pm25')} µg/m³",
      f"- **Period Average AQI:** {stats.get('avg_aqi')} (Peak: {stats.get('max_aqi')}, Min: {stats.get('min_aqi')})",
      f"- **7-Day Trend:** {stats.get('trend')}",
      "",
    ]
    if fc:
      lines.extend([
        "## TimeSeriesSplit ML Benchmark",
        f"- **Best Model:** {fc['best_model']} ({fc['cv_folds']}-fold CV on {fc['train_days']} days)",
        "",
        "| Model | MAE | RMSE | R² |",
        "| --- | ---: | ---: | ---: |",
      ])
      for row in fc["leaderboard"]:
        lines.append(f"| {row['model']} | {row['mae']} | {row['rmse']} | {row['r2']} |")
      lines.extend(["", "## 72-Hour Multi-Horizon Forecast"])
      for h in fc["horizons"]:
        lines.append(f"- **{h['label']} ({h['date']}):** {h['predicted_aqi']} AQI ({h['category']}) · p10–p90: {h['p10']}–{h['p90']}")

    return PlainTextResponse(
      content="\n".join(lines),
      media_type="text/markdown; charset=utf-8",
      headers={"Content-Disposition": f'attachment; filename="atmos_report_{safe}.md"'},
    )

  return app


app = create_app()
