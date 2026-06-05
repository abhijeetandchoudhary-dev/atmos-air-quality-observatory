"""US EPA AQI calculations from pollutant concentrations."""

import numpy as np
import pandas as pd


def _piecewise_aqi(concentration: float, breakpoints: list[tuple]) -> float:
  """Compute AQI using EPA piecewise linear interpolation."""
  if pd.isna(concentration) or concentration < 0:
    return np.nan

  for c_low, c_high, aqi_low, aqi_high in breakpoints:
    if c_low <= concentration <= c_high:
      return ((aqi_high - aqi_low) / (c_high - c_low)) * (concentration - c_low) + aqi_low

  # Above highest breakpoint — cap at 500
  _, c_high, _, aqi_high = breakpoints[-1]
  if concentration > c_high:
    return min(500.0, aqi_high + (concentration - c_high) * 2)
  return np.nan


PM25_BREAKPOINTS = [
  (0.0, 12.0, 0, 50),
  (12.1, 35.4, 51, 100),
  (35.5, 55.4, 101, 150),
  (55.5, 150.4, 151, 200),
  (150.5, 250.4, 201, 300),
  (250.5, 500.4, 301, 500),
]

PM10_BREAKPOINTS = [
  (0, 54, 0, 50),
  (55, 154, 51, 100),
  (155, 254, 101, 150),
  (255, 354, 151, 200),
  (355, 424, 201, 300),
  (425, 604, 301, 500),
]

O3_BREAKPOINTS = [
  (0, 54, 0, 50),
  (55, 70, 51, 100),
  (71, 85, 101, 150),
  (86, 105, 151, 200),
  (106, 200, 201, 300),
]


def pm25_to_aqi(pm25: float) -> float:
  return _piecewise_aqi(pm25, PM25_BREAKPOINTS)


def pm10_to_aqi(pm10: float) -> float:
  return _piecewise_aqi(pm10, PM10_BREAKPOINTS)


def o3_to_aqi(o3: float) -> float:
  return _piecewise_aqi(o3, O3_BREAKPOINTS)


def compute_aqi(row: pd.Series) -> float:
  """Overall AQI = max of sub-indices (EPA standard)."""
  sub_indices = []
  if "pm25" in row and pd.notna(row["pm25"]):
    sub_indices.append(pm25_to_aqi(row["pm25"]))
  if "pm10" in row and pd.notna(row["pm10"]):
    sub_indices.append(pm10_to_aqi(row["pm10"]))
  if "o3" in row and pd.notna(row["o3"]):
    sub_indices.append(o3_to_aqi(row["o3"]))
  return max(sub_indices) if sub_indices else np.nan


def aqi_category(aqi: float) -> str:
  if pd.isna(aqi):
    return "Unknown"
  if aqi <= 50:
    return "Good"
  if aqi <= 100:
    return "Moderate"
  if aqi <= 150:
    return "Unhealthy for Sensitive Groups"
  if aqi <= 200:
    return "Unhealthy"
  if aqi <= 300:
    return "Very Unhealthy"
  return "Hazardous"


def aqi_color(aqi: float) -> str:
  if pd.isna(aqi):
    return "#888888"
  if aqi <= 50:
    return "#00E400"
  if aqi <= 100:
    return "#FFFF00"
  if aqi <= 150:
    return "#FF7E00"
  if aqi <= 200:
    return "#FF0000"
  if aqi <= 300:
    return "#8F3F97"
  return "#7E0023"
