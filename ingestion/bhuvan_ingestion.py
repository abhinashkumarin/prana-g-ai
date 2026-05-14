"""
ingestion/bhuvan_ingestion.py
Fetches Indian soil data from ISRO Bhuvan WMS/WFS services.
Falls back to SoilGrids REST API if Bhuvan credentials are missing.

Output: data/raw/bhuvan_raw.parquet

Usage:
    from ingestion.bhuvan_ingestion import fetch
    df = fetch()
"""

import math
import time
from typing import Optional

import requests

from ingestion._base import (
    get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
)
from config.settings import settings

log = get_logger("bhuvan")

TARGET = settings.TARGETS.get("bhuvan", 5_000)

# Bhuvan WFS endpoint for NBSS soil data
BHUVAN_WFS_URL = "https://bhuvan-app3.nrsc.gov.in/bhuvan/wms"

# SoilGrids fallback — ISRIC REST API (no auth needed)
SOILGRIDS_URL  = "https://rest.isric.org/soilgrids/v2.0/properties/query"

# India bounding box  (lat_min, lat_max, lon_min, lon_max)
INDIA_BBOX = (8.0, 37.0, 68.0, 97.5)

# 5×5 degree grid points covering India
GRID_STEP_DEG = 1.0   # 1-degree grid → ~111 km resolution


def _make_india_grid(step: float = GRID_STEP_DEG) -> list[tuple[float, float]]:
    """Generate (lat, lon) grid points inside India's bounding box."""
    lat_min, lat_max, lon_min, lon_max = INDIA_BBOX
    points = []
    lat = lat_min
    while lat <= lat_max:
        lon = lon_min
        while lon <= lon_max:
            points.append((round(lat, 2), round(lon, 2)))
            lon += step
        lat += step
    return points


def _fetch_soilgrids_point(lat: float, lon: float,
                            session: requests.Session) -> Optional[dict]:
    """Fetch soil properties for one point via SoilGrids REST API."""
    params = {
        "lon":        lon,
        "lat":        lat,
        "property":   ["phh2o", "clay", "sand", "silt", "soc", "bdod", "cec"],
        "depth":      "0-5cm",
        "value":      "mean",
    }
    for attempt in range(settings.RETRY_MAX):
        try:
            r = session.get(SOILGRIDS_URL, params=params, timeout=25)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except Exception as exc:
            wait = settings.RETRY_BACKOFF ** attempt
            log.debug("SoilGrids (%.3f,%.3f) attempt %d: %s", lat, lon, attempt + 1, exc)
            time.sleep(wait)
    return None


def _extract_soil_value(data: dict, prop_name: str) -> str:
    """Extract mean value for a soil property from SoilGrids response."""
    try:
        layers = data.get("properties", {}).get("layers", [])
        for layer in layers:
            if layer.get("name") == prop_name:
                depths = layer.get("depths", [])
                if depths:
                    val = depths[0].get("values", {}).get("mean")
                    if val is not None:
                        # Convert from SoilGrids units to standard
                        # phh2o: divide by 10, clay/sand/silt: divide by 10 → %
                        # bdod: divide by 100 → g/cm³, soc: divide by 10 → dg/kg
                        converters = {
                            "phh2o": lambda v: round(v / 10.0, 1),
                            "clay":  lambda v: round(v / 10.0, 1),
                            "sand":  lambda v: round(v / 10.0, 1),
                            "silt":  lambda v: round(v / 10.0, 1),
                            "soc":   lambda v: round(v / 10.0, 1),
                            "bdod":  lambda v: round(v / 100.0, 2),
                            "cec":   lambda v: round(v / 10.0, 1),
                        }
                        fn = converters.get(prop_name, lambda v: v)
                        return str(fn(val))
    except (KeyError, IndexError, TypeError):
        pass
    return ""


def _classify_soil(sand_pct: str, clay_pct: str, silt_pct: str) -> str:
    """USDA soil texture classification from sand/clay/silt percentages."""
    try:
        sand = float(sand_pct)
        clay = float(clay_pct)
        silt = float(silt_pct)
        if sand >= 85:
            return "Sand"
        elif sand >= 70 and clay < 15:
            return "Loamy Sand"
        elif clay >= 40:
            return "Clay"
        elif clay >= 27 and sand < 45:
            return "Clay Loam"
        elif silt >= 80:
            return "Silt"
        elif clay < 27 and silt >= 50:
            return "Silt Loam"
        elif sand >= 52 and clay < 20:
            return "Sandy Loam"
        else:
            return "Loam"
    except (ValueError, TypeError):
        return "Unknown"


def _fetch_bhuvan_wfs(session: requests.Session) -> list[dict]:
    """
    Attempt to fetch soil data from Bhuvan WFS.
    Returns list of raw records if successful, empty list otherwise.
    """
    if not settings.BHUVAN_TOKEN:
        return []

    url = "https://bhuvan-app3.nrsc.gov.in/bhuvan/wfs"
    params = {
        "SERVICE": "WFS",
        "VERSION": "1.0.0",
        "REQUEST": "GetFeature",
        "TYPENAME": "nbss_soil:soil_series",
        "MAXFEATURES": 5000,
        "OUTPUTFORMAT": "application/json",
        "TOKEN": settings.BHUVAN_TOKEN,
    }
    try:
        r = session.get(url, params=params, timeout=30)
        r.raise_for_status()
        features = r.json().get("features", [])
        log.info("Bhuvan WFS returned %d features", len(features))
        return features
    except Exception as exc:
        log.warning("Bhuvan WFS failed: %s — falling back to SoilGrids", exc)
        return []


def _parse_bhuvan_feature(feat: dict) -> Optional[dict]:
    """Convert Bhuvan WFS GeoJSON feature to universal schema row."""
    props = feat.get("properties", {})
    geom  = feat.get("geometry", {})

    fid        = str(props.get("fid", props.get("id", "")))
    soil_type  = str(props.get("soil_type", props.get("texture", "")))
    state      = str(props.get("state_name", "India"))
    district   = str(props.get("dist_name", ""))
    ph         = str(props.get("ph", ""))
    organic_c  = str(props.get("organic_carbon", ""))
    depth      = str(props.get("depth_cm", ""))

    coords = geom.get("coordinates", [0, 0]) if geom else [0, 0]
    lon = coords[0] if len(coords) > 0 else 0
    lat = coords[1] if len(coords) > 1 else 0

    desc = (
        f"Bhuvan/ISRO soil at lat {lat:.3f}, lon {lon:.3f} "
        f"({district}, {state}). "
        f"Soil type: {soil_type}. pH: {ph}. "
        f"Organic carbon: {organic_c}. Depth: {depth} cm."
    )

    return make_row(
        entity_id   = f"bhuvan_{fid or f'{lat:.3f}_{lon:.3f}'}",
        domain      = "environment",
        name        = f"Soil: {soil_type or 'Unknown'} at ({lat:.2f},{lon:.2f})",
        description = desc,
        key_prop_1  = ph,
        key_prop_2  = soil_type,
        key_prop_3  = organic_c,
        source      = "Bhuvan/ISRO",
        source_id   = fid,
        tags        = (
            f"environment,bhuvan,isro,soil,india,"
            f"{state.lower().replace(' ', '-')},"
            f"{soil_type.lower().replace(' ', '-')}"
        ),
    )


def fetch():
    """Fetch Bhuvan/SoilGrids soil data for India. Returns universal-schema DataFrame."""
    session  = make_session()
    all_rows: list[dict] = []
    seen: set[str] = set()

    # 1. Try Bhuvan WFS first (if token available)
    log.info("Attempting Bhuvan WFS fetch...")
    bhuvan_features = _fetch_bhuvan_wfs(session)
    for feat in bhuvan_features:
        row = _parse_bhuvan_feature(feat)
        if row and row["entity_id"] not in seen:
            seen.add(row["entity_id"])
            all_rows.append(row)
    log.info("Bhuvan WFS rows: %d", len(all_rows))

    # 2. Fill remainder with SoilGrids grid points
    if len(all_rows) < TARGET:
        grid_points = _make_india_grid(GRID_STEP_DEG)
        log.info("Fetching SoilGrids for %d India grid points...", len(grid_points))

        for i, (lat, lon) in enumerate(grid_points):
            if len(all_rows) >= TARGET:
                break

            data = _fetch_soilgrids_point(lat, lon, session)
            polite_sleep(0.4)

            if not data:
                continue

            ph       = _extract_soil_value(data, "phh2o")
            clay     = _extract_soil_value(data, "clay")
            sand     = _extract_soil_value(data, "sand")
            silt     = _extract_soil_value(data, "silt")
            soc      = _extract_soil_value(data, "soc")
            bdod     = _extract_soil_value(data, "bdod")
            cec      = _extract_soil_value(data, "cec")

            soil_class = _classify_soil(sand, clay, silt)

            desc = (
                f"SoilGrids India: soil at lat {lat:.2f}, lon {lon:.2f}. "
                f"pH (H₂O): {ph}. Texture: {soil_class}. "
                f"Clay: {clay}%, Sand: {sand}%, Silt: {silt}%. "
                f"Organic carbon: {soc} dg/kg. "
                f"Bulk density: {bdod} g/cm³. CEC: {cec} mmol(c)/kg."
            )

            # Soil quality tags
            tags = ["environment", "soilgrids", "soil", "india"]
            tags.append(soil_class.lower().replace(" ", "-"))
            if ph:
                try:
                    ph_f = float(ph)
                    if ph_f < 6.0:
                        tags.append("acidic-soil")
                    elif ph_f > 8.0:
                        tags.append("alkaline-soil")
                    else:
                        tags.append("neutral-soil")
                except ValueError:
                    pass
            if soc:
                try:
                    if float(soc) > 15:
                        tags.append("high-organic-carbon")
                except ValueError:
                    pass

            entity_id = f"soilgrids_{lat:.2f}_{lon:.2f}".replace(".", "p")

            if entity_id not in seen:
                seen.add(entity_id)
                all_rows.append(make_row(
                    entity_id   = entity_id,
                    domain      = "environment",
                    name        = f"Soil ({lat:.2f}°N, {lon:.2f}°E): {soil_class}",
                    description = desc,
                    key_prop_1  = ph,
                    key_prop_2  = soil_class,
                    key_prop_3  = soc,
                    source      = "SoilGrids/ISRIC",
                    source_id   = f"{lat:.2f}_{lon:.2f}",
                    tags        = ",".join(tags),
                ))

            if (i + 1) % 100 == 0:
                log.info("  SoilGrids: %d/%d points done, %d rows collected",
                         i + 1, len(grid_points), len(all_rows))

    df = rows_to_df(all_rows[:TARGET])
    path = save_raw(df, "bhuvan_raw")
    log.info("Saved %d Bhuvan/SoilGrids rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")
