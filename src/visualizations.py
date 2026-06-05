"""Plotly charts and Folium maps for the dashboard."""

import folium
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.aqi import aqi_color, aqi_category
from src.cities import CITIES


def aqi_timeseries(daily: pd.DataFrame, city: str) -> go.Figure:
  """Interactive AQI trend line chart."""
  fig = go.Figure()
  colors = [aqi_color(v) for v in daily["aqi"]]

  fig.add_trace(
    go.Scatter(
      x=daily["date"],
      y=daily["aqi"],
      mode="lines+markers",
      name="Daily AQI",
      line=dict(color="#4FC3F7", width=2),
      marker=dict(color=colors, size=8),
      hovertemplate="Date: %{x}<br>AQI: %{y:.1f}<extra></extra>",
    )
  )

  if "aqi_rolling" in daily.columns:
    fig.add_trace(
      go.Scatter(
        x=daily["date"],
        y=daily["aqi_rolling"],
        mode="lines",
        name="7-day Rolling Avg",
        line=dict(color="#FF9800", width=2, dash="dash"),
      )
    )

  for threshold, label, color in [
    (50, "Good", "#00E400"),
    (100, "Moderate", "#FFFF00"),
    (150, "USG", "#FF7E00"),
    (200, "Unhealthy", "#FF0000"),
  ]:
    fig.add_hline(y=threshold, line_dash="dot", line_color=color, opacity=0.4,
                  annotation_text=label, annotation_position="right")

  fig.update_layout(
    title=f"AQI Trend — {city}",
    xaxis_title="Date",
    yaxis_title="AQI",
    template="plotly_dark",
    height=420,
    legend=dict(orientation="h", y=1.1),
    hovermode="x unified",
  )
  return fig


def pollutant_chart(daily: pd.DataFrame) -> go.Figure:
  """Multi-pollutant comparison chart."""
  pollutants = [c for c in ["pm25", "pm10", "co", "no2", "o3"] if c in daily.columns]
  fig = make_subplots(rows=len(pollutants), cols=1, shared_xaxes=True,
                      subplot_titles=[p.upper() for p in pollutants])

  palette = ["#EF5350", "#AB47BC", "#66BB6A", "#FFA726", "#42A5F5"]
  for i, col in enumerate(pollutants, 1):
    fig.add_trace(
      go.Scatter(x=daily["date"], y=daily[col], name=col.upper(),
                 line=dict(color=palette[i - 1], width=1.5), showlegend=False),
      row=i, col=1,
    )

  fig.update_layout(template="plotly_dark", height=140 * len(pollutants), title="Pollutant Levels")
  return fig


def hourly_heatmap(df: pd.DataFrame) -> go.Figure:
  """Heatmap of AQI by hour and day."""
  if df.empty:
    return go.Figure()

  pivot = df.pivot_table(index="hour", columns=df["datetime"].dt.date, values="aqi", aggfunc="mean")
  fig = go.Figure(
    data=go.Heatmap(
      z=pivot.values,
      x=[str(c) for c in pivot.columns],
      y=[f"{h:02d}:00" for h in pivot.index],
      colorscale=[
        [0, "#00E400"], [0.2, "#FFFF00"], [0.4, "#FF7E00"],
        [0.6, "#FF0000"], [0.8, "#8F3F97"], [1, "#7E0023"],
      ],
      colorbar=dict(title="AQI"),
    )
  )
  fig.update_layout(
    title="AQI Heatmap (Hour × Day)",
    template="plotly_dark",
    height=400,
    xaxis_title="Date",
    yaxis_title="Hour",
  )
  return fig


def weekly_bar(weekly: pd.DataFrame) -> go.Figure:
  """Bar chart of average AQI by day of week."""
  colors = [aqi_color(v) for v in weekly["aqi"]]
  fig = px.bar(
    weekly, x="day_of_week", y="aqi", title="Average AQI by Day of Week",
    color_discrete_sequence=["#4FC3F7"],
  )
  fig.update_traces(marker_color=colors)
  fig.update_layout(template="plotly_dark", height=350)
  return fig


def correlation_heatmap(corr: pd.DataFrame) -> go.Figure:
  """Correlation matrix heatmap."""
  fig = go.Figure(
    data=go.Heatmap(
      z=corr.values,
      x=corr.columns,
      y=corr.index,
      colorscale="RdBu_r",
      zmid=0,
      text=corr.round(2).values,
      texttemplate="%{text}",
    )
  )
  fig.update_layout(title="Pollutant Correlation Matrix", template="plotly_dark", height=400)
  return fig


def feature_importance_chart(importance: pd.DataFrame) -> go.Figure:
  """Horizontal bar chart of ML feature importances."""
  fig = px.bar(
    importance, x="importance", y="feature", orientation="h",
    title="Feature Importance (Random Forest)",
    color="importance", color_continuous_scale="Greens",
  )
  fig.update_layout(template="plotly_dark", height=350, showlegend=False)
  return fig


def city_map(city_aqi: list[dict]) -> folium.Map:
  """Folium map with color-coded city markers."""
  if not city_aqi:
    return folium.Map(location=[20, 0], zoom_start=2)

  avg_lat = sum(c["lat"] for c in city_aqi) / len(city_aqi)
  avg_lon = sum(c["lon"] for c in city_aqi) / len(city_aqi)
  m = folium.Map(location=[avg_lat, avg_lon], zoom_start=4, tiles="CartoDB dark_matter")

  for c in city_aqi:
    color = aqi_color(c["aqi"])
    folium.CircleMarker(
      location=[c["lat"], c["lon"]],
      radius=12,
      popup=folium.Popup(
        f"<b>{c['city']}</b><br>AQI: {c['aqi']}<br>{c['category']}",
        max_width=200,
      ),
      color=color,
      fill=True,
      fill_color=color,
      fill_opacity=0.8,
    ).add_to(m)

  return m


def build_city_aqi_list(multi_df: pd.DataFrame) -> list[dict]:
  """Build list of latest AQI per city for map display."""
  if multi_df.empty:
    return []

  result = []
  for city, group in multi_df.groupby("city"):
    latest = group.sort_values("datetime").iloc[-1]
    result.append({
      "city": city,
      "lat": latest["lat"],
      "lon": latest["lon"],
      "aqi": round(latest["aqi"], 1),
      "category": aqi_category(latest["aqi"]),
    })
  return result
