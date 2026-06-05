"""ML models to predict next-day AQI."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"

FEATURE_COLS = [
  "pm25",
  "pm10",
  "co",
  "no2",
  "o3",
  "aqi_lag1",
  "aqi_lag2",
  "aqi_lag3",
  "aqi_rolling7",
  "day_of_week_num",
  "month",
]


def _build_features(daily: pd.DataFrame) -> pd.DataFrame:
  """Engineer lag and rolling features from daily data."""
  df = daily.copy()
  df["date"] = pd.to_datetime(df["date"])
  df = df.sort_values("date").reset_index(drop=True)

  for lag in [1, 2, 3]:
    df[f"aqi_lag{lag}"] = df["aqi"].shift(lag)

  df["aqi_rolling7"] = df["aqi"].rolling(window=7, min_periods=1).mean()
  df["day_of_week_num"] = df["date"].dt.dayofweek
  df["month"] = df["date"].dt.month
  df["target_aqi"] = df["aqi"].shift(-1)  # next-day AQI

  return df.dropna(subset=["target_aqi"])


def train_model(
  daily: pd.DataFrame,
  model_type: str = "random_forest",
) -> tuple[object, dict, pd.DataFrame]:
  """Train Linear Regression or Random Forest on daily features."""
  featured = _build_features(daily)
  if len(featured) < 10:
    raise ValueError(f"Need at least 10 days of data for training, got {len(featured)}")

  available = [c for c in FEATURE_COLS if c in featured.columns]
  X = featured[available].fillna(featured[available].median())
  y = featured["target_aqi"]

  X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, shuffle=False
  )

  if model_type == "linear_regression":
    model = LinearRegression()
  else:
    model = RandomForestRegressor(n_estimators=100, max_depth=8, random_state=42)

  model.fit(X_train, y_train)
  y_pred = model.predict(X_test)

  metrics = {
    "mae": round(mean_absolute_error(y_test, y_pred), 2),
    "rmse": round(np.sqrt(mean_squared_error(y_test, y_pred)), 2),
    "r2": round(r2_score(y_test, y_pred), 3),
    "model_type": model_type,
    "train_samples": len(X_train),
    "test_samples": len(X_test),
  }

  if hasattr(model, "feature_importances_"):
    importance = pd.DataFrame(
      {"feature": available, "importance": model.feature_importances_}
    ).sort_values("importance", ascending=False)
  else:
    importance = pd.DataFrame(
      {"feature": available, "importance": np.abs(model.coef_)}
    ).sort_values("importance", ascending=False)

  return model, metrics, importance


def predict_next_day(model: object, daily: pd.DataFrame) -> dict:
  """Predict AQI for the day after the latest observation."""
  featured = _build_features(daily)
  if featured.empty:
    return {"predicted_aqi": None, "confidence": "low"}

  available = [c for c in FEATURE_COLS if c in featured.columns]
  latest = featured.iloc[[-1]]
  X = latest[available].fillna(featured[available].median())

  pred = float(model.predict(X)[0])
  pred = max(0, min(500, pred))

  from src.aqi import aqi_category

  return {
    "predicted_aqi": round(pred, 1),
    "predicted_category": aqi_category(pred),
    "prediction_date": (pd.to_datetime(latest["date"].iloc[0]) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
    "confidence": "moderate",
  }


def save_model(model: object, city: str) -> Path:
  MODEL_DIR.mkdir(parents=True, exist_ok=True)
  safe = city.replace(",", "").replace(" ", "_").lower()
  path = MODEL_DIR / f"aqi_model_{safe}.joblib"
  joblib.dump(model, path)
  return path


def load_model(city: str) -> object | None:
  safe = city.replace(",", "").replace(" ", "_").lower()
  path = MODEL_DIR / f"aqi_model_{safe}.joblib"
  return joblib.load(path) if path.exists() else None
