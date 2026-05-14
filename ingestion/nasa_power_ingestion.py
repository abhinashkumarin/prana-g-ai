"""
ingestion/nasa_power_ingestion.py
Fetches multi-year climate data for Indian states via NASA POWER REST API.
No API key required.

Parameters fetched per location:
  T2M      — temperature at 2m (°C)
  PRECTOTCORR — precipitation (mm/day)
  RH2M     — relative humidity at 2m (%)
  WS10M    — wind speed at 10m (m/s)
  ALLSKY_SFC_SW_DWN — solar irradiance (kWh/m²/day)
  PS       — surface pressure (kPa)

Output: data/raw/nasa_power_raw.parquet

Usage:
    from ingestion.nasa_power_ingestion import fetch
    df = fetch()
"""

import time
from typing import Optional

import pandas as pd
import requests

from ingestion._base import get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
from config.settings import settings

log = get_logger("nasa_power")

NASA_POWER_URL = "https://power.larc.nasa.gov/api/temporal/climatology/point"

PARAMETERS = "T2M,PRECTOTCORR,RH2M,WS10M,ALLSKY_SFC_SW_DWN,PS"

# (city, state, lat, lon)
INDIA_LOCATIONS: list[tuple[str, str, float, float]] = [
    ("Delhi",                "Delhi",               28.6139, 77.2090),
    ("Mumbai",               "Maharashtra",         19.0760, 72.8777),
    ("Bengaluru",            "Karnataka",           12.9716, 77.5946),
    ("Hyderabad",            "Telangana",           17.3850, 78.4867),
    ("Chennai",              "Tamil Nadu",          13.0827, 80.2707),
    ("Kolkata",              "West Bengal",         22.5726, 88.3639),
    ("Ahmedabad",            "Gujarat",             23.0225, 72.5714),
    ("Pune",                 "Maharashtra",         18.5204, 73.8567),
    ("Jaipur",               "Rajasthan",           26.9124, 75.7873),
    ("Jodhpur",              "Rajasthan",           26.2389, 73.0243),
    ("Lucknow",              "Uttar Pradesh",       26.8467, 80.9462),
    ("Patna",                "Bihar",               25.5941, 85.1376),
    ("Bhopal",               "Madhya Pradesh",      23.2599, 77.4126),
    ("Chandigarh",           "Chandigarh",          30.7333, 76.7794),
    ("Bhubaneswar",          "Odisha",              20.2961, 85.8245),
    ("Guwahati",             "Assam",               26.1445, 91.7362),
    ("Raipur",               "Chhattisgarh",        21.2514, 81.6296),
    ("Ranchi",               "Jharkhand",           23.3441, 85.3096),
    ("Thiruvananthapuram",   "Kerala",               8.5241, 76.9366),
    ("Srinagar",             "J&K",                 34.0837, 74.7973),
    ("Dehradun",             "Uttarakhand",         30.3165, 78.0322),
    ("Shimla",               "Himachal Pradesh",    31.1048, 77.1734),
    ("Leh",                  "Ladakh",              34.1526, 77.5771),
    ("Imphal",               "Manipur",             24.8170, 93.9368),
    ("Shillong",             "Meghalaya",           25.5788, 91.8933),
    ("Agartala",             "Tripura",             23.8315, 91.2868),
    ("Gangtok",              "Sikkim",              27.3314, 88.6138),
    ("Itanagar",             "Arunachal Pradesh",   27.0844, 93.6053),
    ("Panaji",               "Goa",                 15.4909, 73.8278),
    ("Port Blair",           "Andaman & Nicobar",   11.6234, 92.7265),
    # District-level coverage for Rajasthan (agriculture-heavy)
    ("Barmer",               "Rajasthan",           25.7463, 71.3936),
    ("Bikaner",              "Rajasthan",           28.0229, 73.3119),
    ("Udaipur",              "Rajasthan",           24.5854, 73.7125),
    ("Kota",                 "Rajasthan",           25.2138, 75.8648),
    ("Sri Ganganagar",       "Rajasthan",           29.9038, 73.8772),
    # Punjab / Haryana — wheat belt
    ("Ludhiana",             "Punjab",              30.9010, 75.8573),
    ("Amritsar",             "Punjab",              31.6340, 74.8723),
    ("Rohtak",               "Haryana",             28.8955, 76.6066),
    ("Hisar",                "Haryana",             29.1492, 75.7217),
    # UP — Gangetic plain
    ("Varanasi",             "Uttar Pradesh",       25.3176, 82.9739),
    ("Allahabad",            "Uttar Pradesh",       25.4358, 81.8463),
    ("Agra",                 "Uttar Pradesh",       27.1767, 78.0081),
    # Maharashtra
    ("Nagpur",               "Maharashtra",         21.1458, 79.0882),
    ("Aurangabad",           "Maharashtra",         19.8762, 75.3433),
    # Gujarat
    ("Surat",                "Gujarat",             21.1702, 72.8311),
    ("Rajkot",               "Gujarat",             22.3039, 70.8022),
    # Karnataka
    ("Mangaluru",            "Karnataka",           12.9141, 74.8560),
    ("Mysuru",               "Karnataka",           12.2958, 76.6394),
    # Andhra Pradesh
    ("Vijayawada",           "Andhra Pradesh",      16.5062, 80.6480),
    ("Visakhapatnam",        "Andhra Pradesh",      17.6868, 83.2185),
]


def _fetch_point(lat: float, lon: float, session: requests.Session) -> Optional[dict]:
    """Fetch climatology data for one lat/lon point."""
    params = {
        "parameters": PARAMETERS,
        "community":  "RE",
        "longitude":  lon,
        "latitude":   lat,
        "format":     "JSON",
    }
    try:
        r = session.get(NASA_POWER_URL, params=params, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        log.warning("NASA POWER fetch failed (%.4f, %.4f): %s", lat, lon, exc)
        return None


def _extract_annual(data: dict, param: str) -> Optional[float]:
    """Extract the annual mean value for a parameter."""
    try:
        props = data["properties"]["parameter"][param]
        annual = props.get("ANN")
        if annual is not None and annual != -999.0:
            return round(float(annual), 3)
        # Fallback: mean of monthly values
        monthly = [v for k, v in props.items() if k != "ANN" and v != -999.0]
        if monthly:
            return round(sum(monthly) / len(monthly), 3)
    except (KeyError, TypeError, ValueError):
        pass
    return None


def fetch() -> pd.DataFrame:
    """Fetch NASA POWER climate data for all India locations."""
    session = make_session()
    rows = []

    log.info("Fetching NASA POWER climate data for %d locations...", len(INDIA_LOCATIONS))

    for city, state, lat, lon in INDIA_LOCATIONS:
        data = _fetch_point(lat, lon, session)
        polite_sleep(0.4)

        temp     = _extract_annual(data, "T2M")          if data else None
        precip   = _extract_annual(data, "PRECTOTCORR")  if data else None
        humidity = _extract_annual(data, "RH2M")         if data else None
        wind     = _extract_annual(data, "WS10M")        if data else None
        solar    = _extract_annual(data, "ALLSKY_SFC_SW_DWN") if data else None

        desc = (
            f"NASA POWER long-term climatology for {city}, {state}, India "
            f"(lat {lat:.4f}, lon {lon:.4f}). "
            f"Annual mean temperature: {temp}°C. "
            f"Annual precipitation: {precip} mm/day. "
            f"Relative humidity: {humidity}%. "
            f"Wind speed: {wind} m/s. "
            f"Solar irradiance: {solar} kWh/m²/day."
        )

        tags = [
            "environment", "nasa-power", "climate", "india",
            state.lower().replace(" ", "-").replace("&", "and"),
        ]
        if temp is not None:
            if temp > 30:
                tags.append("hot-climate")
            elif temp < 10:
                tags.append("cold-climate")
        if precip is not None:
            if precip > 6:
                tags.append("high-rainfall")
            elif precip < 2:
                tags.append("arid")

        rows.append(make_row(
            entity_id   = f"nasa_power_{city.lower().replace(' ', '_')}",
            domain      = "environment",
            name        = f"Climate: {city}, {state}",
            description = desc,
            key_prop_1  = str(temp)    if temp    is not None else "",
            key_prop_2  = str(precip)  if precip  is not None else "",
            key_prop_3  = str(humidity) if humidity is not None else "",
            source      = "NASA POWER",
            source_id   = f"{city}_{state}",
            tags        = ",".join(tags),
        ))
        log.info("  %s (%s): temp=%.1f°C precip=%.2f mm/day",
                 city, state,
                 temp or float("nan"),
                 precip or float("nan"))

    df = rows_to_df(rows)
    path = save_raw(df, "nasa_power_raw")
    log.info("Saved %d NASA POWER rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")
