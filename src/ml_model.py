"""ML models to predict next-day AQI."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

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


def benchmark_and_forecast(daily: pd.DataFrame, horizon: int = 3) -> dict:
  """Leakage-safe TimeSeriesSplit 3-model benchmark + multi-horizon forecast with p10-p90 CI."""
  from src.aqi import aqi_category

  df = daily.copy()
  df["date"] = pd.to_datetime(df["date"])
  df = df.sort_values("date").reset_index(drop=True)
  if len(df) < 12:
    raise ValueError(f"Need at least 12 days of daily telemetry for Forecast Lab, got {len(df)}")

  for lag in (1, 2, 3):
    df[f"aqi_lag{lag}"] = df["aqi"].shift(lag)
  df["aqi_rolling7"] = df["aqi"].rolling(window=7, min_periods=1).mean()
  df["day_of_week_num"] = df["date"].dt.dayofweek
  df["month"] = df["date"].dt.month
  df["target_aqi"] = df["aqi"].shift(-1)

  available = [c for c in FEATURE_COLS if c in df.columns]
  train_df = df.dropna(subset=["target_aqi"]).copy()
  medians = train_df[available].median(numeric_only=True)
  X = train_df[available].fillna(medians)
  y = train_df["target_aqi"].astype(float)

  n_splits = min(5, max(2, len(train_df) // 6))
  tscv = TimeSeriesSplit(n_splits=n_splits)

  candidates = {
    "HistGradientBoosting": lambda: HistGradientBoostingRegressor(
      max_depth=4, learning_rate=0.08, max_iter=160, min_samples_leaf=3, random_state=42
    ),
    "Random Forest": lambda: RandomForestRegressor(
      n_estimators=160, max_depth=8, min_samples_leaf=2, random_state=42
    ),
    "Ridge Regression": lambda: make_pipeline(StandardScaler(), Ridge(alpha=2.0)),
  }

  leaderboard: list[dict] = []
  best_name = "Random Forest"
  best_mae = float("inf")
  residuals_by_model: dict[str, list[float]] = {}

  for name, factory in candidates.items():
    preds_all: list[float] = []
    actuals_all: list[float] = []
    for tr_idx, va_idx in tscv.split(X):
      est = factory()
      est.fit(X.iloc[tr_idx], y.iloc[tr_idx])
      p = np.clip(est.predict(X.iloc[va_idx]), 0.0, 500.0)
      preds_all.extend(p.tolist())
      actuals_all.extend(y.iloc[va_idx].tolist())

    mae = float(mean_absolute_error(actuals_all, preds_all))
    rmse = float(np.sqrt(mean_squared_error(actuals_all, preds_all)))
    r2 = float(r2_score(actuals_all, preds_all))
    residuals_by_model[name] = [a - p for a, p in zip(actuals_all, preds_all)]
    leaderboard.append({
      "model": name,
      "mae": round(mae, 2),
      "rmse": round(rmse, 2),
      "r2": round(r2, 3),
      "is_best": False,
    })
    if mae < best_mae:
      best_mae = mae
      best_name = name

  leaderboard.sort(key=lambda r: r["mae"])
  for row in leaderboard:
    row["is_best"] = row["model"] == best_name

  best_model = candidates[best_name]()
  best_model.fit(X, y)

  # Empirical residual quantiles for calibrated p10-p90 uncertainty bands
  res_arr = np.asarray(residuals_by_model[best_name], dtype=float)
  q10 = float(np.percentile(res_arr, 10))
  q90 = float(np.percentile(res_arr, 90))

  # Feature importance via permutation importance on full fit
  perm = permutation_importance(best_model, X, y, n_repeats=8, random_state=42)
  imp_raw = np.maximum(0.0, perm.importances_mean)
  total_imp = float(imp_raw.sum()) or 1.0
  drivers = sorted(
    [
      {"feature": feat, "importance": round(float(val / total_imp), 4)}
      for feat, val in zip(available, imp_raw)
    ],
    key=lambda d: d["importance"],
    reverse=True,
  )

  # Iterative multi-horizon forecast anchored on actual latest observation
  latest = df.iloc[-1]
  recent_aqi = list(df["aqi"].tail(7).astype(float))
  cur_date = pd.to_datetime(latest["date"])
  pollutant_snapshot = {
    c: float(latest[c]) if pd.notna(latest.get(c)) else float(medians.get(c, 0.0))
    for c in ["pm25", "pm10", "co", "no2", "o3"]
    if c in available
  }

  # Determine dominant pollutant label
  dom = "PM2.5"
  if pollutant_snapshot.get("pm10", 0) > pollutant_snapshot.get("pm25", 0) * 1.8:
    dom = "PM10"

  horizons: list[dict] = []
  for step in range(1, horizon + 1):
    next_date = cur_date + pd.Timedelta(days=step)
    row_dict = dict(pollutant_snapshot)
    row_dict["aqi_lag1"] = recent_aqi[-1]
    row_dict["aqi_lag2"] = recent_aqi[-2] if len(recent_aqi) >= 2 else recent_aqi[-1]
    row_dict["aqi_lag3"] = recent_aqi[-3] if len(recent_aqi) >= 3 else recent_aqi[-1]
    row_dict["aqi_rolling7"] = float(np.mean(recent_aqi[-7:]))
    row_dict["day_of_week_num"] = next_date.dayofweek
    row_dict["month"] = next_date.month

    X_next = pd.DataFrame([{c: row_dict[c] for c in available}]).fillna(medians)
    pred = float(np.clip(best_model.predict(X_next)[0], 0.0, 500.0))
    spread = 1.0 + (step - 1) * 0.28
    low = float(np.clip(pred + q10 * spread, 0.0, 500.0))
    high = float(np.clip(pred + q90 * spread, 0.0, 500.0))
    if low > pred:
      low = max(0.0, pred - abs(q10) * spread)
    if high < pred:
      high = min(500.0, pred + abs(q90) * spread)

    horizons.append({
      "step": step,
      "label": "Tomorrow" if step == 1 else f"Day+{step}",
      "horizon_tag": f"+{step * 24}h",
      "date": next_date.strftime("%Y-%m-%d"),
      "predicted_aqi": round(pred, 1),
      "p10": round(low, 1),
      "p90": round(high, 1),
      "category": aqi_category(pred),
      "primary_pollutant": dom,
    })
    recent_aqi.append(pred)

  observed_tail = [
    {"date": pd.to_datetime(r["date"]).strftime("%Y-%m-%d"), "aqi": round(float(r["aqi"]), 1)}
    for _, r in df.tail(10).iterrows()
  ]

  return {
    "best_model": best_name,
    "cv_folds": n_splits,
    "train_days": len(train_df),
    "leaderboard": leaderboard,
    "feature_drivers": drivers,
    "observed_tail": observed_tail,
    "horizons": horizons,
  }
