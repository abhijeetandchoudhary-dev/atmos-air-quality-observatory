"""City coordinates and metadata for air quality monitoring."""

CITIES = {
  "Delhi, India": {"lat": 28.6139, "lon": 77.2090, "country": "IN", "cpcb": True},
  "Mumbai, India": {"lat": 19.0760, "lon": 72.8777, "country": "IN", "cpcb": True},
  "Bangalore, India": {"lat": 12.9716, "lon": 77.5946, "country": "IN", "cpcb": True},
  "Chennai, India": {"lat": 13.0827, "lon": 80.2707, "country": "IN", "cpcb": True},
  "Kolkata, India": {"lat": 22.5726, "lon": 88.3639, "country": "IN", "cpcb": True},
  "Hyderabad, India": {"lat": 17.3850, "lon": 78.4867, "country": "IN", "cpcb": True},
  "Beijing, China": {"lat": 39.9042, "lon": 116.4074, "country": "CN", "cpcb": False},
  "London, UK": {"lat": 51.5074, "lon": -0.1278, "country": "GB", "cpcb": False},
  "New York, USA": {"lat": 40.7128, "lon": -74.0060, "country": "US", "cpcb": False},
  "Los Angeles, USA": {"lat": 34.0522, "lon": -118.2437, "country": "US", "cpcb": False},
  "Tokyo, Japan": {"lat": 35.6762, "lon": 139.6503, "country": "JP", "cpcb": False},
  "Paris, France": {"lat": 48.8566, "lon": 2.3522, "country": "FR", "cpcb": False},
}

AQI_CATEGORIES = [
  (0, 50, "Good", "#00E400"),
  (51, 100, "Moderate", "#FFFF00"),
  (101, 150, "Unhealthy for Sensitive Groups", "#FF7E00"),
  (151, 200, "Unhealthy", "#FF0000"),
  (201, 300, "Very Unhealthy", "#8F3F97"),
  (301, 500, "Hazardous", "#7E0023"),
]
