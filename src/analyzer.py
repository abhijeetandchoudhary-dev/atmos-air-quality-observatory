"""Trend analysis and pollution pattern detection."""

import pandas as pd


def hourly_pattern(df: pd.DataFrame) -> pd.DataFrame:
  """Average AQI by hour of day."""
  if df.empty:
    return pd.DataFrame()
  return (
    df.groupby("hour")
    .agg(aqi=("aqi", "mean"), pm25=("pm25", "mean"))
    .reset_index()
    .sort_values("hour")
  )


def weekly_pattern(df: pd.DataFrame) -> pd.DataFrame:
  """Average AQI by day of week."""
  if df.empty:
    return pd.DataFrame()
  order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
  grouped = df.groupby("day_of_week").agg(aqi=("aqi", "mean"), pm25=("pm25", "mean")).reset_index()
  grouped["day_of_week"] = pd.Categorical(grouped["day_of_week"], categories=order, ordered=True)
  return grouped.sort_values("day_of_week")


def pollutant_correlation(df: pd.DataFrame) -> pd.DataFrame:
  """Correlation matrix of pollutants."""
  cols = [c for c in ["pm25", "pm10", "co", "no2", "o3", "aqi"] if c in df.columns]
  if len(cols) < 2:
    return pd.DataFrame()
  return df[cols].corr()


def rolling_trend(daily: pd.DataFrame, window: int = 7) -> pd.DataFrame:
  """7-day rolling average of AQI."""
  if daily.empty:
    return daily
  out = daily.copy()
  out["aqi_rolling"] = out["aqi"].rolling(window=window, min_periods=1).mean()
  return out


def peak_pollution_hours(df: pd.DataFrame, top_n: int = 3) -> list[dict]:
  """Identify hours with highest average pollution."""
  hourly = hourly_pattern(df)
  if hourly.empty:
    return []
  top = hourly.nlargest(top_n, "aqi")
  return [{"hour": int(r["hour"]), "aqi": round(r["aqi"], 1)} for _, r in top.iterrows()]
