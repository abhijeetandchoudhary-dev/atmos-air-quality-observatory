"""CLI script to fetch and cache air quality data."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.cities import CITIES
from src.data_fetcher import fetch_air_quality
from src.data_processor import clean_data, daily_aggregate, summary_stats


def main():
  parser = argparse.ArgumentParser(description="Fetch air quality data")
  parser.add_argument("--city", default="Delhi, India", choices=list(CITIES.keys()))
  parser.add_argument("--days", type=int, default=30)
  parser.add_argument("--source", default="open_meteo", choices=["open_meteo", "openaq"])
  args = parser.parse_args()

  print(f"Fetching {args.days} days for {args.city}...")
  df = clean_data(fetch_air_quality(args.city, days=args.days, source=args.source))
  daily = daily_aggregate(df)
  stats = summary_stats(df)

  print(f"\n  Data points: {stats.get('data_points')}")
  print(f"  Current AQI: {stats.get('current_aqi')} ({stats.get('current_category')})")
  print(f"  Avg AQI:     {stats.get('avg_aqi')}")
  print(f"  Trend:       {stats.get('trend')}")
  print(f"\n  Saved to data/cache/")


if __name__ == "__main__":
  main()
