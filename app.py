"""Environmental Air Quality Analysis + Prediction Dashboard."""

import streamlit as st
import pandas as pd
from streamlit_folium import st_folium

from src.analyzer import hourly_pattern, peak_pollution_hours, pollutant_correlation, rolling_trend, weekly_pattern
from src.cities import CITIES
from src.data_fetcher import fetch_air_quality, fetch_multi_city
from src.data_processor import clean_data, daily_aggregate, summary_stats
from src.ml_model import predict_next_day, train_model
from src.visualizations import (
  aqi_timeseries,
  build_city_aqi_list,
  city_map,
  correlation_heatmap,
  feature_importance_chart,
  hourly_heatmap,
  pollutant_chart,
  weekly_bar,
)

st.set_page_config(
  page_title="Air Quality Dashboard",
  page_icon="🌍",
  layout="wide",
  initial_sidebar_state="expanded",
)

st.markdown(
  """
  <style>
    .metric-card {
      background: linear-gradient(135deg, #1A2332 0%, #0E1117 100%);
      border: 1px solid #2E7D32;
      border-radius: 12px;
      padding: 1.2rem;
      text-align: center;
    }
    .aqi-good { color: #00E400; font-size: 2.5rem; font-weight: bold; }
    .aqi-moderate { color: #FFFF00; font-size: 2.5rem; font-weight: bold; }
    .aqi-bad { color: #FF0000; font-size: 2.5rem; font-weight: bold; }
    .source-badge {
      background: #2E7D32; color: white; padding: 2px 8px;
      border-radius: 4px; font-size: 0.75rem;
    }
  </style>
  """,
  unsafe_allow_html=True,
)


@st.cache_data(ttl=3600, show_spinner=False)
def load_data(city: str, days: int, source: str) -> pd.DataFrame:
  df = fetch_air_quality(city, days=days, source=source)
  return clean_data(df)


@st.cache_data(ttl=3600, show_spinner=False)
def load_map_data(cities: list[str], days: int) -> pd.DataFrame:
  return clean_data(fetch_multi_city(cities, days=days))


def aqi_css_class(aqi: float) -> str:
  if pd.isna(aqi):
    return "aqi-moderate"
  if aqi <= 100:
    return "aqi-good" if aqi <= 50 else "aqi-moderate"
  return "aqi-bad"


# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
  st.image("https://img.icons8.com/fluency/96/air-quality.png", width=64)
  st.title("🌍 Air Quality")
  st.caption("Real-time environmental monitoring & ML prediction")

  city = st.selectbox("Select City", list(CITIES.keys()), index=0)
  days = st.slider("Days of History", 7, 90, 30)
  source = st.selectbox("Data Source", ["open_meteo", "openaq"],
                        format_func=lambda x: "Open-Meteo (free)" if x == "open_meteo" else "OpenAQ (API key)")
  model_type = st.selectbox("ML Model", ["random_forest", "linear_regression"],
                            format_func=lambda x: "Random Forest" if x == "random_forest" else "Linear Regression")

  openaq_api_key = ""
  if source == "openaq":
    openaq_api_key = st.text_input("OpenAQ API Key", type="password",
                                   help="Free at https://explore.openaq.org/")
    if not openaq_api_key:
      st.warning("OpenAQ requires a free API key.")

  st.divider()
  st.markdown("**About**")
  st.markdown(
    "Pulls real air quality data, analyses pollution trends, "
    "and predicts next-day AQI using scikit-learn."
  )
  st.markdown('<span class="source-badge">Open-Meteo API</span>', unsafe_allow_html=True)

# ── Load Data ────────────────────────────────────────────────────────────────
with st.spinner(f"Fetching air quality data for {city}..."):
  try:
    if source == "openaq":
      raw = fetch_air_quality(city, days=days, source="openaq", api_key=openaq_api_key)
      df = clean_data(raw)
    else:
      df = load_data(city, days, source)
  except Exception as e:
    st.error(f"Failed to fetch data: {e}")
    st.stop()

if df.empty:
  st.error("No data available for this city. Try another city or data source.")
  st.stop()

daily = daily_aggregate(df)
daily = rolling_trend(daily)
stats = summary_stats(df)

# ── Header KPIs ──────────────────────────────────────────────────────────────
st.title("Environmental Air Quality Dashboard")
st.markdown(f"**{city}** · Last {days} days · Source: {df['source'].iloc[0]}")

col1, col2, col3, col4, col5 = st.columns(5)
with col1:
  aqi_val = stats.get("current_aqi", "—")
  css = aqi_css_class(stats.get("current_aqi"))
  st.markdown(f'<div class="metric-card"><div class="{css}">{aqi_val}</div><div>Current AQI</div></div>',
              unsafe_allow_html=True)
with col2:
  st.metric("Category", stats.get("current_category", "—"))
with col3:
  st.metric("PM2.5", f"{stats.get('current_pm25', '—')} µg/m³")
with col4:
  st.metric("30-day Avg AQI", stats.get("avg_aqi", "—"))
with col5:
  st.metric("Trend", stats.get("trend", "—"))

st.divider()

# ── Tabs ─────────────────────────────────────────────────────────────────────
tab_trends, tab_pollutants, tab_map, tab_ml, tab_analysis = st.tabs(
  ["📈 Trends", "🧪 Pollutants", "🗺️ Global Map", "🤖 ML Prediction", "📊 Analysis"]
)

with tab_trends:
  st.plotly_chart(aqi_timeseries(daily, city), use_container_width=True)

  c1, c2 = st.columns(2)
  with c1:
    weekly = weekly_pattern(df)
    if not weekly.empty:
      st.plotly_chart(weekly_bar(weekly), use_container_width=True)
  with c2:
    st.plotly_chart(hourly_heatmap(df), use_container_width=True)

  peaks = peak_pollution_hours(df)
  if peaks:
    st.info("Peak pollution hours: " + ", ".join(f"{p['hour']:02d}:00 (AQI {p['aqi']})" for p in peaks))

with tab_pollutants:
  st.plotly_chart(pollutant_chart(daily), use_container_width=True)

  corr = pollutant_correlation(df)
  if not corr.empty:
    st.plotly_chart(correlation_heatmap(corr), use_container_width=True)

  st.subheader("Raw Data Preview")
  st.dataframe(
    df[["datetime", "pm25", "pm10", "co", "no2", "o3", "aqi", "aqi_category"]].tail(48),
    use_container_width=True,
  )

with tab_map:
  st.subheader("Multi-City Air Quality Map")
  indian_cities = [c for c, m in CITIES.items() if m.get("cpcb")]
  map_cities = st.multiselect("Cities to display", list(CITIES.keys()), default=indian_cities[:4])

  if map_cities:
    with st.spinner("Loading map data..."):
      multi_df = load_map_data(map_cities, days=7)
    city_list = build_city_aqi_list(multi_df)
    if city_list:
      m = city_map(city_list)
      st_folium(m, width=None, height=500, returned_objects=[])
    else:
      st.warning("Could not load map data.")

with tab_ml:
  st.subheader("Next-Day AQI Prediction")
  st.markdown(
    "Trains a **" + ("Random Forest" if model_type == "random_forest" else "Linear Regression") +
    "** model on historical daily features (lag AQI, rolling averages, pollutants)."
  )

  if len(daily) < 10:
    st.warning(f"Need at least 10 days of data for ML. Currently have {len(daily)} days.")
  else:
    try:
      model, metrics, importance = train_model(daily, model_type=model_type)
      prediction = predict_next_day(model, daily)

      mc1, mc2, mc3, mc4 = st.columns(4)
      mc1.metric("Predicted AQI", prediction.get("predicted_aqi", "—"))
      mc2.metric("Category", prediction.get("predicted_category", "—"))
      mc3.metric("For Date", prediction.get("prediction_date", "—"))
      mc4.metric("Model R²", metrics.get("r2", "—"))

      mc5, mc6, mc7 = st.columns(3)
      mc5.metric("MAE", metrics.get("mae"))
      mc6.metric("RMSE", metrics.get("rmse"))
      mc7.metric("Training Samples", metrics.get("train_samples"))

      if model_type == "random_forest":
        st.plotly_chart(feature_importance_chart(importance), use_container_width=True)

      st.success(
        f"Model predicts AQI **{prediction.get('predicted_aqi')}** "
        f"({prediction.get('predicted_category')}) for {prediction.get('prediction_date')}."
      )
    except Exception as e:
      st.error(f"Model training failed: {e}")

with tab_analysis:
  st.subheader("Pollution Trend Analysis")

  hourly = hourly_pattern(df)
  if not hourly.empty:
    import plotly.express as px
    fig = px.line(hourly, x="hour", y="aqi", markers=True, title="Diurnal AQI Pattern",
                  labels={"hour": "Hour of Day", "aqi": "Average AQI"})
    fig.update_layout(template="plotly_dark", height=350)
    st.plotly_chart(fig, use_container_width=True)

  ac1, ac2 = st.columns(2)
  with ac1:
    st.markdown("**Summary Statistics**")
    st.json(stats)
  with ac2:
    st.markdown("**Daily AQI Distribution**")
    st.bar_chart(daily.set_index("date")["aqi"])

st.divider()
st.caption(
  "Data: [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api) · "
  "ML: scikit-learn · Built with Streamlit"
)
