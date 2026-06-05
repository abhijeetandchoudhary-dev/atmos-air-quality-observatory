# Environmental Air Quality Analysis + Prediction Dashboard

> Real-time air quality monitoring dashboard with pollution trend analysis, interactive maps, and next-day AQI prediction using scikit-learn. Built for environmental data science portfolios.

A web dashboard that pulls **real air quality data**, analyses pollution trends, predicts future AQI using ML, and visualises results on interactive maps and charts.
![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Streamlit](https://img.shields.io/badge/Streamlit-1.32+-red)
![scikit-learn](https://img.shields.io/badge/scikit--learn-ML-orange)

## Features

- **Real-time data** from [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api) (free, no API key)
- Optional [OpenAQ](https://openaq.org/) integration (free API key)
- **12 cities** including 6 Indian metros (Delhi, Mumbai, Bangalore, Chennai, Kolkata, Hyderabad)
- **US EPA AQI** calculation from PM2.5, PM10, O₃
- **Trend analysis** — hourly patterns, weekly cycles, correlation matrix
- **ML prediction** — Random Forest or Linear Regression for next-day AQI
- **Interactive visualisations** — Plotly charts + Folium maps
- **Dark-themed Streamlit UI**

## Quick Start

```bash
# Clone and install
cd air-quality-dashboard
pip install -r requirements.txt

# Run dashboard
streamlit run app.py
```

Open http://localhost:8501 in your browser.

## Project Structure

```
air-quality-dashboard/
├── app.py                  # Streamlit dashboard (main entry)
├── requirements.txt
├── src/
│   ├── aqi.py              # US EPA AQI calculations
│   ├── cities.py           # City coordinates (incl. Indian metros)
│   ├── data_fetcher.py     # Open-Meteo & OpenAQ API clients
│   ├── data_processor.py   # pandas cleaning & aggregation
│   ├── analyzer.py         # Trend & pattern analysis
│   ├── ml_model.py         # scikit-learn prediction models
│   └── visualizations.py   # Plotly charts & Folium maps
├── scripts/
│   └── fetch_data.py       # CLI data fetcher
├── data/cache/             # Auto-cached API responses
└── models/                 # Saved ML models
```

## Data Sources

| Source | API Key | Coverage |
|--------|---------|----------|
| **Open-Meteo** (default) | None | Global, hourly PM2.5/PM10/O₃/CO/NO₂ |
| **OpenAQ v3** | Free at [explore.openaq.org](https://explore.openaq.org/) | Global ground-station measurements |

### CPCB India

Indian cities (Delhi, Mumbai, etc.) are included with coordinates aligned to CPCB monitoring regions. Data is sourced via Open-Meteo's air quality model which incorporates global reanalysis including Indian subcontinent coverage.

## ML Model

Predicts **next-day AQI** using:

- Lag features (AQI t-1, t-2, t-3)
- 7-day rolling average
- Current pollutant levels (PM2.5, PM10, CO, NO₂, O₃)
- Day of week and month

Models: `RandomForestRegressor` (default) or `LinearRegression`

Metrics reported: MAE, RMSE, R²

## Deploy on Streamlit Cloud (Free)

1. Push this repo to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Connect your repo, set **Main file path** to `app.py`
4. Deploy — no secrets needed for Open-Meteo

Optional: Add `OPENAQ_API_KEY` in Streamlit Secrets for OpenAQ source.

## CLI

```bash
python scripts/fetch_data.py --city "Delhi, India" --days 30
```

## Tech Stack

- **Data**: pandas, requests
- **Visualisation**: plotly, folium, matplotlib, seaborn
- **ML**: scikit-learn
- **Dashboard**: Streamlit + streamlit-folium
- **Deployment**: Streamlit Cloud

## License

MIT
