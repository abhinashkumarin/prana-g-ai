"""
search/location_api.py
PRANA-G Location Context API.

Single entry point: get_location_context(lat, lon)

Returns a unified JSON context for any India location:
  {
    "location":     { city, state, district, lat, lon },
    "soil":         { ph, texture, clay%, sand%, soc, bulk_density },
    "climate":      { temp_current, temp_annual, precip, humidity, solar },
    "agriculture":  { main_crops, nearest_agri_records },
    "weather_live": { temp_c, humidity_pct, precip_mm, wind_kmh },
  }

Response time target: <100ms (uses parquet cache + Open-Meteo live)

Usage:
    from search.location_api import get_location_context
    ctx = get_location_context(26.23, 73.02)   # Jodhpur
    print(ctx)
"""

import json
import logging
import math
import time
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

from config.settings import settings

log = logging.getLogger("search.location_api")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

# ── Internal caches (loaded once) ────────────────────────────────────────────
_soil_df:    Optional[pd.DataFrame] = None
_climate_df: Optional[pd.DataFrame] = None
_agri_df:    Optional[pd.DataFrame] = None

OPENMETEO_URL = "https://api.open-meteo.com/v1/forecast"
OPENMETEO_VARS = (
    "temperature_2m,relative_humidity_2m,precipitation,"
    "wind_speed_10m,surface_pressure,cloud_cover,weather_code"
)

# Reverse geocoding: static city→district→state lookup (lat/lon approximate)
# Minimal inline lookup for India cities used in the index
INDIA_CITY_LOOKUP: list[tuple[str, str, str, float, float]] = [
    ("Delhi",               "Delhi",        "Delhi",              28.6139, 77.2090),
    ("Mumbai",              "Mumbai",       "Maharashtra",        19.0760, 72.8777),
    ("Bengaluru",           "Bengaluru",    "Karnataka",          12.9716, 77.5946),
    ("Hyderabad",           "Hyderabad",    "Telangana",          17.3850, 78.4867),
    ("Chennai",             "Chennai",      "Tamil Nadu",         13.0827, 80.2707),
    ("Kolkata",             "Kolkata",      "West Bengal",        22.5726, 88.3639),
    ("Ahmedabad",           "Ahmedabad",    "Gujarat",            23.0225, 72.5714),
    ("Jaipur",              "Jaipur",       "Rajasthan",          26.9124, 75.7873),
    ("Jodhpur",             "Jodhpur",      "Rajasthan",          26.2389, 73.0243),
    ("Lucknow",             "Lucknow",      "Uttar Pradesh",      26.8467, 80.9462),
    ("Patna",               "Patna",        "Bihar",              25.5941, 85.1376),
    ("Chandigarh",          "Chandigarh",   "Chandigarh",         30.7333, 76.7794),
    ("Bhubaneswar",         "Khordha",      "Odisha",             20.2961, 85.8245),
    ("Guwahati",            "Kamrup Metro", "Assam",              26.1445, 91.7362),
    ("Thiruvananthapuram",  "TVM",          "Kerala",              8.5241, 76.9366),
    ("Srinagar",            "Srinagar",     "J&K",                34.0837, 74.7973),
    ("Dehradun",            "Dehradun",     "Uttarakhand",        30.3165, 78.0322),
    ("Leh",                 "Leh",          "Ladakh",             34.1526, 77.5771),
    ("Panaji",              "North Goa",    "Goa",                15.4909, 73.8278),
    ("Shimla",              "Shimla",       "Himachal Pradesh",   31.1048, 77.1734),
    ("Barmer",              "Barmer",       "Rajasthan",          25.7463, 71.3936),
    ("Bikaner",             "Bikaner",      "Rajasthan",          28.0229, 73.3119),
    ("Udaipur",             "Udaipur",      "Rajasthan",          24.5854, 73.7125),
    ("Ludhiana",            "Ludhiana",     "Punjab",             30.9010, 75.8573),
    ("Amritsar",            "Amritsar",     "Punjab",             31.6340, 74.8723),
    ("Varanasi",            "Varanasi",     "Uttar Pradesh",      25.3176, 82.9739),
    ("Nagpur",              "Nagpur",       "Maharashtra",        21.1458, 79.0882),
    ("Vijayawada",          "Krishna",      "Andhra Pradesh",     16.5062, 80.6480),
    ("Visakhapatnam",       "Visakhapatnam","Andhra Pradesh",     17.6868, 83.2185),
    ("Kochi",               "Ernakulam",    "Kerala",              9.9312, 76.2673),
]


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in km between two lat/lon points."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) *
         math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    return R * 2 * math.asin(math.sqrt(a))


def _nearest_city(lat: float, lon: float) -> dict:
    """Find nearest city from the inline lookup table."""
    best_city, best_dist, best_district, best_state = "Unknown", 9999.0, "Unknown", "India"
    for city, district, state, clat, clon in INDIA_CITY_LOOKUP:
        d = _haversine(lat, lon, clat, clon)
        if d < best_dist:
            best_dist, best_city, best_district, best_state = d, city, district, state
    return {
        "city":     best_city,
        "district": best_district,
        "state":    best_state,
        "dist_km":  round(best_dist, 1),
    }


# ── Lazy parquet loaders ──────────────────────────────────────────────────────

def _load_soil_df() -> pd.DataFrame:
    global _soil_df
    if _soil_df is None:
        candidates = [
            settings.RAW_DIR / "soilgrids_raw.parquet",
            settings.RAW_DIR / "bhuvan_raw.parquet",
        ]
        frames = []
        for p in candidates:
            if p.exists():
                frames.append(pd.read_parquet(p))
        _soil_df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        log.info("Soil index loaded: %d rows", len(_soil_df))
    return _soil_df


def _load_climate_df() -> pd.DataFrame:
    global _climate_df
    if _climate_df is None:
        p = settings.RAW_DIR / "nasa_power_raw.parquet"
        _climate_df = pd.read_parquet(p) if p.exists() else pd.DataFrame()
        log.info("Climate index loaded: %d rows", len(_climate_df))
    return _climate_df


def _load_agri_df() -> pd.DataFrame:
    global _agri_df
    if _agri_df is None:
        p = settings.RAW_DIR / "agristack_raw.parquet"
        _agri_df = pd.read_parquet(p) if p.exists() else pd.DataFrame()
        log.info("AgriStack index loaded: %d rows", len(_agri_df))
    return _agri_df


# ── Context builders ──────────────────────────────────────────────────────────

def _get_soil_context(lat: float, lon: float) -> dict:
    """Find nearest soil record in the index."""
    df = _load_soil_df()
    if df.empty:
        return {"error": "soil data not available"}

    # Try to extract lat/lon from source_id field
    # SoilGrids entity_ids like "sg_26p50_73p00"
    result = {}
    best_dist = 9999.0
    best_row  = None

    for _, row in df.iterrows():
        sid = str(row.get("source_id", ""))
        # Try to parse lat/lon from source_id "26.50_73.00"
        try:
            parts = sid.split("_")
            if len(parts) >= 2:
                rlat = float(parts[0])
                rlon = float(parts[1])
                d = _haversine(lat, lon, rlat, rlon)
                if d < best_dist:
                    best_dist = d
                    best_row  = row
        except (ValueError, IndexError):
            continue

    if best_row is not None:
        desc = str(best_row.get("description", ""))
        result = {
            "ph":            best_row.get("key_prop_1", ""),
            "texture":       best_row.get("key_prop_2", ""),
            "organic_carbon": best_row.get("key_prop_3", ""),
            "description":   desc[:200],
            "source":        best_row.get("source", ""),
            "distance_km":   round(best_dist, 1),
        }
    else:
        result = {"error": "no nearby soil record found"}

    return result


def _get_climate_context(lat: float, lon: float, nearest_city: str) -> dict:
    """Find climate data for nearest city in NASA POWER index."""
    df = _load_climate_df()
    if df.empty:
        return {"error": "climate data not available"}

    # Search by name match first
    mask = df["name"].str.contains(nearest_city, case=False, na=False)
    hits = df[mask]

    if hits.empty:
        # Fallback: nearest source_id parse
        return {"error": f"no climate data for {nearest_city}"}

    row = hits.iloc[0]
    return {
        "annual_temp_c":    row.get("key_prop_1", ""),
        "precip_mm_day":    row.get("key_prop_2", ""),
        "humidity_pct":     row.get("key_prop_3", ""),
        "source":           row.get("source", ""),
        "description":      str(row.get("description", ""))[:200],
    }


def _get_agriculture_context(state: str) -> dict:
    """Return top crops for the given state from AgriStack."""
    df = _load_agri_df()
    if df.empty:
        return {"error": "agriculture data not available"}

    mask = df["name"].str.contains(state, case=False, na=False)
    hits = df[mask].head(20)

    if hits.empty:
        return {"crops": [], "note": f"no AgriStack data for {state}"}

    crops = []
    for _, row in hits.iterrows():
        name_parts = str(row.get("name", "")).split("—")
        crop = name_parts[0].strip() if name_parts else ""
        if crop and crop not in crops:
            crops.append(crop)
        if len(crops) >= 8:
            break

    return {
        "state":       state,
        "main_crops":  crops,
        "total_records_in_state": int(mask.sum()),
    }


def _get_live_weather(lat: float, lon: float) -> dict:
    """Fetch real-time weather from Open-Meteo (free, no key)."""
    params = {
        "latitude":  lat,
        "longitude": lon,
        "current":   OPENMETEO_VARS,
        "timezone":  "Asia/Kolkata",
    }
    try:
        r = requests.get(OPENMETEO_URL, params=params, timeout=8)
        r.raise_for_status()
        current = r.json().get("current", {})
        return {
            "temp_c":           current.get("temperature_2m"),
            "humidity_pct":     current.get("relative_humidity_2m"),
            "precip_mm":        current.get("precipitation"),
            "wind_kmh":         current.get("wind_speed_10m"),
            "pressure_hpa":     current.get("surface_pressure"),
            "cloud_cover_pct":  current.get("cloud_cover"),
            "timestamp":        current.get("time"),
            "source":           "Open-Meteo",
        }
    except Exception as exc:
        log.warning("Live weather fetch failed: %s", exc)
        return {"error": str(exc)}


# ── Main API ──────────────────────────────────────────────────────────────────

def get_location_context(
    lat: float,
    lon: float,
    include_live_weather: bool = True,
) -> dict:
    """
    Return complete context for any India location.

    Args:
        lat:                  latitude (decimal degrees)
        lon:                  longitude (decimal degrees)
        include_live_weather: fetch real-time weather (adds ~300ms)

    Returns:
        dict with keys: location, soil, climate, agriculture, weather_live
    """
    t0 = time.time()

    # 1. Reverse geocode
    geo = _nearest_city(lat, lon)

    # 2. Soil
    soil = _get_soil_context(lat, lon)

    # 3. Climate (historical annual)
    climate = _get_climate_context(lat, lon, geo["city"])

    # 4. Agriculture
    agri = _get_agriculture_context(geo["state"])

    # 5. Live weather (optional)
    weather_live = {}
    if include_live_weather:
        weather_live = _get_live_weather(lat, lon)

    elapsed_ms = round((time.time() - t0) * 1000, 1)

    return {
        "location": {
            "lat":      lat,
            "lon":      lon,
            "city":     geo["city"],
            "district": geo["district"],
            "state":    geo["state"],
            "nearest_city_km": geo["dist_km"],
        },
        "soil":         soil,
        "climate":      climate,
        "agriculture":  agri,
        "weather_live": weather_live,
        "_meta": {
            "elapsed_ms":   elapsed_ms,
            "sources_used": ["SoilGrids", "NASA POWER", "AgriStack", "Open-Meteo"],
        },
    }


if __name__ == "__main__":
    # Quick test: Jodhpur
    ctx = get_location_context(26.2389, 73.0243)
    print(json.dumps(ctx, indent=2))
