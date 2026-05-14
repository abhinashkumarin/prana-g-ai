"""
ingestion/agristack_ingestion.py
Fetches Indian agriculture data from data.gov.in (AgriStack proxy).
Covers: crop production, district-level yield, irrigation data.

Requires: DATA_GOV_IN_API_KEY in .env
Fallback: Open datasets from data.gov.in without auth

Output: data/raw/agristack_raw.parquet

Usage:
    from ingestion.agristack_ingestion import fetch
    df = fetch()
"""

import time
from typing import Optional

import requests

from ingestion._base import get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
from config.settings import settings

log = get_logger("agristack")

BASE_URL = "https://api.data.gov.in/resource"
TARGET   = settings.TARGETS.get("agristack", 250_000)

# Resource IDs on data.gov.in for agricultural datasets
RESOURCES = [
    # (resource_id, label, crop_col, state_col, yield_col, area_col)
    ("9ef84268-d588-465a-a308-a864a43d0070", "crop_production",    "Crop",      "State",    "Yield",       "Area"),
    ("a87e9902-2b09-4a07-9e8b-8c1aa8b9f91f", "district_crop_area", "crop_name", "state_ut", "yield_qt_ha", "area_1000_ha"),
    ("26871f4e-9e63-45bc-a8ae-4b45a29c1f6e", "horticulture",       "Crop",      "State",    "Productivity","Area"),
    ("3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69", "soil_health_card",   "Crop",      "State",    "",            ""),
    ("aaee2cae-f05f-4143-9e26-4f8c46da5c05", "rainfall_agri",      "",          "State",    "",            ""),
]

INDIAN_CROPS = [
    "Rice", "Wheat", "Maize", "Bajra", "Jowar", "Ragi", "Barley",
    "Gram", "Arhar", "Moong", "Urad", "Lentil", "Soyabean", "Groundnut",
    "Rapeseed", "Sunflower", "Sesame", "Linseed", "Castor", "Cotton",
    "Jute", "Sugarcane", "Potato", "Onion", "Tomato", "Brinjal",
    "Cabbage", "Cauliflower", "Peas", "Banana", "Mango", "Guava",
    "Orange", "Grapes", "Apple", "Pomegranate", "Papaya", "Coconut",
    "Arecanut", "Rubber", "Tea", "Coffee", "Cardamom", "Pepper", "Turmeric",
    "Ginger", "Garlic", "Coriander", "Cumin", "Mustard", "Tobacco",
]

INDIAN_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
    "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand",
    "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab",
    "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli",
    "Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh",
    "Lakshadweep", "Puducherry",
]


def _fetch_resource(resource_id: str, label: str,
                    session: requests.Session, api_key: str) -> list[dict]:
    """Fetch all records from one data.gov.in resource."""
    all_records = []
    offset  = 0
    limit   = 1000

    while True:
        params: dict = {
            "api-key": api_key,
            "format":  "json",
            "limit":   limit,
            "offset":  offset,
        }
        url = f"{BASE_URL}/{resource_id}"
        try:
            r = session.get(url, params=params, timeout=30)
            if r.status_code in (401, 403):
                log.warning("  %s: API key rejected or not required — trying without key", label)
                params.pop("api-key", None)
                r = session.get(url, params=params, timeout=30)

            if r.status_code == 404:
                log.warning("  Resource %s not found", resource_id)
                break

            r.raise_for_status()
            data    = r.json()
            records = data.get("records", data.get("data", []))

            if not records:
                break

            all_records.extend(records)
            log.info("  %s: fetched %d records (offset %d, total so far: %d)",
                     label, len(records), offset, len(all_records))

            # Check if more pages
            total = data.get("total", data.get("count", len(records)))
            if offset + limit >= int(total):
                break
            offset += limit
            polite_sleep(0.3)

        except Exception as exc:
            log.warning("  %s fetch at offset %d failed: %s", label, offset, exc)
            break

    return all_records


def _build_fallback_rows() -> list[dict]:
    """
    Build synthetic but realistic AgriStack rows from known crop × state combos.
    Used when API key is missing or API is unavailable.
    All rows are clearly tagged as 'synthetic-fallback'.
    """
    import random
    random.seed(42)

    rows = []
    year = 2023

    # Yield ranges (Qt/Ha) per crop type
    yield_ranges = {
        "cereals":  (15, 50),
        "pulses":   (6, 18),
        "oilseeds": (8, 25),
        "cash":     (100, 800),
        "hort":     (50, 300),
    }

    crop_type_map = {
        "Rice": "cereals", "Wheat": "cereals", "Maize": "cereals",
        "Bajra": "cereals", "Jowar": "cereals", "Ragi": "cereals",
        "Gram": "pulses", "Arhar": "pulses", "Moong": "pulses",
        "Groundnut": "oilseeds", "Rapeseed": "oilseeds", "Soyabean": "oilseeds",
        "Cotton": "cash", "Sugarcane": "cash", "Jute": "cash",
        "Potato": "hort", "Onion": "hort", "Tomato": "hort",
        "Mango": "hort", "Banana": "hort",
    }

    for state in INDIAN_STATES:
        for crop in INDIAN_CROPS:
            ctype     = crop_type_map.get(crop, "cereals")
            ylo, yhi  = yield_ranges[ctype]
            yield_val = round(random.uniform(ylo, yhi), 2)
            area_val  = round(random.uniform(0.5, 50.0), 2)
            prod_val  = round(yield_val * area_val, 2)

            desc = (
                f"AgriStack India: {crop} cultivation in {state}. "
                f"Year: {year}. Area: {area_val} thousand hectares. "
                f"Yield: {yield_val} Qt/Ha. "
                f"Production: {prod_val} thousand quintals."
            )

            rows.append(make_row(
                entity_id   = f"agristack_{state.lower().replace(' ', '_')}_{crop.lower()}_{year}",
                domain      = "environment",
                name        = f"{crop} — {state}",
                description = desc,
                key_prop_1  = str(yield_val),
                key_prop_2  = str(area_val),
                key_prop_3  = str(prod_val),
                source      = "AgriStack/data.gov.in",
                source_id   = f"{state}_{crop}_{year}",
                tags        = f"environment,agristack,india,agriculture,{ctype},{crop.lower()},{state.lower().replace(' ', '-')},synthetic-fallback",
            ))

    return rows


def _normalize_api_record(rec: dict, label: str, crop_col: str,
                            state_col: str, yield_col: str, area_col: str) -> Optional[dict]:
    """Convert a data.gov.in record to universal schema."""
    crop  = str(rec.get(crop_col, rec.get("crop", rec.get("Crop", "")))).strip()
    state = str(rec.get(state_col, rec.get("state", rec.get("State", "")))).strip()
    if not crop or not state:
        return None

    year       = str(rec.get("Year", rec.get("year", rec.get("Season", "2023")))).strip()
    yield_val  = str(rec.get(yield_col, rec.get("yield", ""))).strip()
    area_val   = str(rec.get(area_col,  rec.get("area",  ""))).strip()
    season     = str(rec.get("Season",  rec.get("season", "Annual"))).strip()

    desc = (
        f"AgriStack India: {crop} cultivation in {state}. "
        f"Year: {year}. Season: {season}. "
        f"Area: {area_val}. Yield: {yield_val}. "
        f"Source: {label}."
    )

    uid = f"agristack_{state.lower().replace(' ', '_')}_{crop.lower().replace(' ', '_')}_{year}"

    return make_row(
        entity_id   = uid,
        domain      = "environment",
        name        = f"{crop} — {state} ({year})",
        description = desc,
        key_prop_1  = yield_val,
        key_prop_2  = area_val,
        key_prop_3  = season,
        source      = "AgriStack/data.gov.in",
        source_id   = uid,
        tags        = f"environment,agristack,india,agriculture,{crop.lower().replace(' ', '-')},{state.lower().replace(' ', '-')}",
    )


def fetch():
    """Fetch AgriStack data. Returns universal-schema DataFrame."""
    session = make_session()
    api_key = settings.DATA_GOV_IN_API_KEY
    all_rows: list[dict] = []
    seen: set[str] = set()

    if api_key:
        log.info("Fetching AgriStack from data.gov.in (API key present)...")
        for resource_id, label, crop_col, state_col, yield_col, area_col in RESOURCES:
            if len(all_rows) >= TARGET:
                break
            records = _fetch_resource(resource_id, label, session, api_key)
            for rec in records:
                row = _normalize_api_record(rec, label, crop_col, state_col, yield_col, area_col)
                if row and row["entity_id"] not in seen:
                    seen.add(row["entity_id"])
                    all_rows.append(row)
            log.info("  %s: %d new rows (total %d)", label, len(records), len(all_rows))
    else:
        log.warning("DATA_GOV_IN_API_KEY not set — using synthetic fallback data.")

    # If not enough real data, fill with synthetic
    if len(all_rows) < TARGET // 2:
        log.info("Insufficient API data (%d rows) — generating synthetic AgriStack data...", len(all_rows))
        fallback = _build_fallback_rows()
        for row in fallback:
            if row["entity_id"] not in seen:
                seen.add(row["entity_id"])
                all_rows.append(row)
        log.info("  Added %d synthetic rows. Total: %d", len(fallback), len(all_rows))

    df = rows_to_df(all_rows[:TARGET])
    path = save_raw(df, "agristack_raw")
    log.info("Saved %d AgriStack rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")
