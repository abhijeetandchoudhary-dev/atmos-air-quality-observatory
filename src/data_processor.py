"""Clean and aggregate air quality data."""

import pandas as pd

from src.aqi import aqi_category, aqi_color, compute_aqi


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
  """Standardize column names, handle missing values, compute AQI."""
  if df.empty:
    return df

  out = df.copy()
  out["datetime"] = pd.to_datetime(out["datetime"])
  out = out.sort_values("datetime").reset_index(drop=True)

  for col in ["pm25", "pm10", "co", "no2", "o3"]:
    if col in out.columns:
      out[col] = pd.to_numeric(out[col], errors="coerce")

  # Interpolate short gaps (up to 3 hours)
  pollutant_cols = [c for c in ["pm25", "pm10", "co", "no2", "o3"] if c in out.columns]
  out[pollutant_cols] = out[pollutant_cols].interpolate(method="linear", limit=3)

  if "us_aqi" not in out.columns or out["us_aqi"].isna().all():
    out["aqi"] = out.apply(compute_aqi, axis=1)
  else:
    out["aqi"] = out["us_aqi"].fillna(out.apply(compute_aqi, axis=1))

  out["aqi_category"] = out["aqi"].apply(aqi_category)
  out["aqi_color"] = out["aqi"].apply(aqi_color)
  out["date"] = out["datetime"].dt.date
  out["hour"] = out["datetime"].dt.hour
  out["day_of_week"] = out["datetime"].dt.day_name()
  out["month"] = out["datetime"].dt.month

  return out


def daily_aggregate(df: pd.DataFrame) -> pd.DataFrame:
  """Aggregate hourly data to daily means."""
  if df.empty:
    return df

  agg = (
    df.groupby("date")
    .agg(
      pm25=("pm25", "mean"),
      pm10=("pm10", "mean"),
      co=("co", "mean"),
      no2=("no2", "mean"),
      o3=("o3", "mean"),
      aqi=("aqi", "mean"),
      aqi_max=("aqi", "max"),
      aqi_min=("aqi", "min"),
    )
    .reset_index()
  )
  agg["date"] = pd.to_datetime(agg["date"])
  agg["aqi_category"] = agg["aqi"].apply(aqi_category)
  return agg


def summary_stats(df: pd.DataFrame) -> dict:
  """Compute summary statistics for dashboard KPIs."""
  if df.empty:
    return {}

  daily = daily_aggregate(df)
  latest = df.iloc[-1]

  return {
    "current_aqi": round(latest["aqi"], 1) if pd.notna(latest.get("aqi")) else None,
    "current_category": latest.get("aqi_category", "Unknown"),
    "current_pm25": round(latest["pm25"], 1) if pd.notna(latest.get("pm25")) else None,
    "avg_aqi": round(daily["aqi"].mean(), 1),
    "max_aqi": round(daily["aqi_max"].max(), 1),
    "min_aqi": round(daily["aqi_min"].min(), 1),
    "avg_pm25": round(daily["pm25"].mean(), 1) if "pm25" in daily else None,
    "trend": _compute_trend(daily["aqi"]),
    "data_points": len(df),
    "days": len(daily),
  }


def _compute_trend(series: pd.Series) -> str:
  """Simple trend: compare last 7 days vs prior 7 days."""
  if len(series) < 14:
    if len(series) < 2:
      return "Insufficient data"
    diff = series.iloc[-1] - series.iloc[0]
  else:
    recent = series.iloc[-7:].mean()
    prior = series.iloc[-14:-7].mean()
    diff = recent - prior

  if diff > 10:
    return "Worsening (up)"
  if diff < -10:
    return "Improving (down)"
  return "Stable"
