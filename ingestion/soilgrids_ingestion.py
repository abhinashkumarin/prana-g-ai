"""
ingestion/soilgrids_ingestion.py
Fetches high-resolution soil data from ISRIC SoilGrids v2 REST API.
Covers all of India at 0.5-degree grid resolution with 7 soil properties.

No API key required.

Output: data/raw/soilgrids_raw.parquet

Usage:
    from ingestion.soilgrids_ingestion import fetch
    df = fetch()
"""

import time
from typing import Optional

from ingestion._base import (
    get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
)
from config.settings import settings

log = get_logger("soilgrids")

TARGET         = settings.TARGETS.get("soilgrids", 10_000)
SOILGRIDS_URL  = "https://rest.isric.org/soilgrids/v2.0/properties/query"
GRID_STEP_DEG  = 0.5     # 0.5-degree ~ 55 km resolution

# India bounding box
INDIA_BBOX = (8.0, 37.5, 68.0, 97.5)

# Soil properties and their SoilGrids names + unit conversions
SOIL_PROPERTIES = {
    "phh2o": ("pH (H₂O)",           lambda v: round(v / 10.0, 1)),
    "clay":  ("Clay %",             lambda v: round(v / 10.0, 1)),
    "sand":  ("Sand %",             lambda v: round(v / 10.0, 1)),
    "silt":  ("Silt %",             lambda v: round(v / 10.0, 1)),
    "soc":   ("Organic Carbon dg/kg", lambda v: round(v / 10.0, 1)),
    "bdod":  ("Bulk Density g/cm³", lambda v: round(v / 100.0, 2)),
    "cec":   ("CEC mmol(c)/kg",     lambda v: round(v / 10.0, 1)),
    "nitrogen": ("Nitrogen cg/kg",  lambda v: round(v / 100.0, 2)),
}

# Depth layers to fetch
DEPTHS = ["0-5cm", "5-15cm", "15-30cm"]


def _make_grid() -> list[tuple[float, float]]:
    """Generate lat/lon grid points covering India."""
    lat_min, lat_max, lon_min, lon_max = INDIA_BBOX
    points = []
    lat = lat_min
    while lat <= lat_max:
        lon = lon_min
        while lon <= lon_max:
            points.append((round(lat, 2), round(lon, 2)))
            lon = round(lon + GRID_STEP_DEG, 2)
        lat = round(lat + GRID_STEP_DEG, 2)
    return points


def _fetch_point(lat: float, lon: float, session) -> Optional[dict]:
    """Fetch soil properties for one lat/lon point."""
    params = {
        "lon":      lon,
        "lat":      lat,
        "property": list(SOIL_PROPERTIES.keys()),
        "depth":    DEPTHS,
        "value":    ["mean", "uncertainty"],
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
            log.debug("SoilGrids (%.2f,%.2f) attempt %d: %s", lat, lon, attempt + 1, exc)
            time.sleep(wait)
    return None


def _parse_properties(data: dict) -> dict[str, dict[str, str]]:
    """
    Extract property values at each depth from SoilGrids response.
    Returns {prop_name: {depth_label: value_str}}
    """
    result: dict[str, dict[str, str]] = {}
    layers = data.get("properties", {}).get("layers", [])
    for layer in layers:
        name     = layer.get("name", "")
        conv_fn  = SOIL_PROPERTIES.get(name, (name, lambda v: v))[1]
        result[name] = {}
        for depth_info in layer.get("depths", []):
            depth_label = depth_info.get("label", "")
            mean_val    = depth_info.get("values", {}).get("mean")
            if mean_val is not None:
                try:
                    result[name][depth_label] = str(conv_fn(mean_val))
                except (TypeError, ValueError):
                    result[name][depth_label] = ""
    return result


def _classify_texture(props: dict[str, dict[str, str]], depth: str = "0-5cm") -> str:
    """Simple USDA texture classification from clay/sand/silt at a depth."""
    try:
        clay = float(props.get("clay", {}).get(depth, "0") or "0")
        sand = float(props.get("sand", {}).get(depth, "0") or "0")
        silt = float(props.get("silt", {}).get(depth, "0") or "0")

        if clay >= 40:
            return "Clay"
        elif clay >= 27 and sand < 45:
            return "Clay Loam"
        elif sand >= 85:
            return "Sand"
        elif sand >= 70 and clay < 15:
            return "Loamy Sand"
        elif silt >= 80:
            return "Silt"
        elif silt >= 50 and clay < 27:
            return "Silt Loam"
        elif sand >= 52 and clay < 20:
            return "Sandy Loam"
        else:
            return "Loam"
    except (ValueError, TypeError):
        return "Unknown"


def _build_row(lat: float, lon: float, props: dict[str, dict[str, str]]) -> dict:
    """Build universal schema row from parsed soil properties."""
    depth0  = "0-5cm"
    depth1  = "5-15cm"
    depth2  = "15-30cm"

    ph0     = props.get("phh2o",    {}).get(depth0, "")
    ph1     = props.get("phh2o",    {}).get(depth1, "")
    clay0   = props.get("clay",     {}).get(depth0, "")
    sand0   = props.get("sand",     {}).get(depth0, "")
    silt0   = props.get("silt",     {}).get(depth0, "")
    soc0    = props.get("soc",      {}).get(depth0, "")
    soc1    = props.get("soc",      {}).get(depth1, "")
    bdod0   = props.get("bdod",     {}).get(depth0, "")
    cec0    = props.get("cec",      {}).get(depth0, "")
    nitro0  = props.get("nitrogen", {}).get(depth0, "")

    texture = _classify_texture(props, depth0)

    desc = (
        f"SoilGrids India: soil profile at lat {lat:.2f}°N, lon {lon:.2f}°E. "
        f"Surface (0-5cm): pH {ph0}, texture {texture}, "
        f"clay {clay0}%, sand {sand0}%, silt {silt0}%. "
        f"Organic carbon {soc0} dg/kg (5-15cm: {soc1}). "
        f"Bulk density {bdod0} g/cm³. CEC {cec0} mmol(c)/kg. "
        f"Nitrogen {nitro0} cg/kg. "
        f"Subsurface pH (5-15cm): {ph1}."
    )

    # Build tags
    tags = ["environment", "soilgrids", "isric", "soil", "india"]
    tags.append(texture.lower().replace(" ", "-"))
    if ph0:
        try:
            ph_f = float(ph0)
            if ph_f < 6.0:
                tags.append("acidic")
            elif ph_f > 8.0:
                tags.append("alkaline")
            else:
                tags.append("neutral-ph")
        except ValueError:
            pass
    if soc0:
        try:
            if float(soc0) > 20:
                tags.append("high-organic-carbon")
            elif float(soc0) < 5:
                tags.append("low-organic-carbon")
        except ValueError:
            pass

    entity_id = f"sg_{str(lat).replace('.', 'p')}_{str(lon).replace('.', 'p')}"

    return make_row(
        entity_id   = entity_id,
        domain      = "environment",
        name        = f"Soil ({lat:.1f}°N, {lon:.1f}°E): {texture}",
        description = desc,
        key_prop_1  = ph0,
        key_prop_2  = texture,
        key_prop_3  = soc0,
        source      = "SoilGrids/ISRIC",
        source_id   = f"{lat:.2f}_{lon:.2f}",
        tags        = ",".join(tags),
    )


def fetch():
    """Fetch SoilGrids data for India grid. Returns universal-schema DataFrame."""
    session     = make_session()
    grid_points = _make_grid()
    all_rows: list[dict] = []
    seen: set[str]       = set()

    log.info("SoilGrids India — %d grid points (step=%.1f°), target %d rows",
             len(grid_points), GRID_STEP_DEG, TARGET)

    for i, (lat, lon) in enumerate(grid_points):
        if len(all_rows) >= TARGET:
            break

        raw = _fetch_point(lat, lon, session)
        polite_sleep(0.35)

        if not raw:
            log.debug("No data at (%.2f, %.2f) — skipping", lat, lon)
            continue

        props = _parse_properties(raw)
        if not props:
            continue

        row = _build_row(lat, lon, props)
        if row["entity_id"] not in seen:
            seen.add(row["entity_id"])
            all_rows.append(row)

        if (i + 1) % 50 == 0:
            log.info("  Progress: %d/%d grid points, %d rows collected",
                     i + 1, len(grid_points), len(all_rows))

    df = rows_to_df(all_rows)
    path = save_raw(df, "soilgrids_raw")
    log.info("Saved %d SoilGrids rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")
