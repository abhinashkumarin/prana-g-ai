"""
ingestion/materials_ingestion.py
Fetches crystal structure data from the Materials Project via mp-api.

Requires: pip install mp-api
API key: set MP_API_KEY in .env

Output: data/raw/materials_raw.parquet

Usage:
    from ingestion.materials_ingestion import fetch
    df = fetch()
"""

import os
from typing import Optional

from ingestion._base import get_logger, make_row, rows_to_df, save_raw
from config.settings import settings

log = get_logger("materials_project")

TARGET = settings.TARGETS.get("materials_project", 10_000)

# Properties to fetch from Materials Project
MP_FIELDS = [
    "material_id", "formula_pretty", "structure",
    "energy_per_atom", "formation_energy_per_atom",
    "band_gap", "is_stable", "is_metal",
    "density", "volume",
    "theoretical", "elements",
    "symmetry",
]

# Filters for useful materials
CRITERIA = {
    "is_stable": True,
}


def _parse_material(mat) -> Optional[dict]:
    """Convert Materials Project document to universal schema row."""
    try:
        mp_id   = str(getattr(mat, "material_id", ""))
        formula = str(getattr(mat, "formula_pretty", ""))
        e_pa    = getattr(mat, "energy_per_atom", None)
        ef_pa   = getattr(mat, "formation_energy_per_atom", None)
        bg      = getattr(mat, "band_gap", None)
        is_metal= getattr(mat, "is_metal", None)
        density = getattr(mat, "density", None)
        symmetry= getattr(mat, "symmetry", None)
        elements= getattr(mat, "elements", [])

        spacegroup = ""
        crystal_sys = ""
        if symmetry:
            spacegroup  = str(getattr(symmetry, "symbol", ""))
            crystal_sys = str(getattr(symmetry, "crystal_system", ""))

        elem_str = ",".join(str(e) for e in elements[:10]) if elements else ""

        is_semiconductor = False
        if bg is not None:
            try:
                if 0 < float(bg) < 4.0:
                    is_semiconductor = True
            except (TypeError, ValueError):
                pass

        desc = (
            f"Materials Project material {mp_id}: {formula}. "
            f"Formation energy: {ef_pa} eV/atom. "
            f"Band gap: {bg} eV. "
            f"{'Metal' if is_metal else 'Non-metal'}. "
            f"Density: {density} g/cm³. "
            f"Crystal system: {crystal_sys}. Spacegroup: {spacegroup}. "
            f"Elements: {elem_str}."
        )

        tags = ["materials", "materials-project", crystal_sys.lower()]
        if is_metal:
            tags.append("metal")
        else:
            tags.append("non-metal")
        if is_semiconductor:
            tags.append("semiconductor")
        if ef_pa is not None:
            try:
                if float(ef_pa) < -1.5:
                    tags.append("highly-stable")
            except (TypeError, ValueError):
                pass

        return make_row(
            entity_id   = f"mp_{mp_id}",
            domain      = "materials",
            name        = formula,
            description = desc,
            key_prop_1  = str(ef_pa) if ef_pa is not None else "",
            key_prop_2  = str(bg)    if bg    is not None else "",
            key_prop_3  = spacegroup,
            source      = "Materials Project",
            source_id   = mp_id,
            tags        = ",".join(tags),
        )
    except Exception as exc:
        log.debug("Failed to parse material: %s", exc)
        return None


def fetch():
    """Fetch Materials Project data. Returns universal-schema DataFrame."""
    api_key = settings.MP_API_KEY
    if not api_key:
        log.error("MP_API_KEY not set in .env — cannot fetch Materials Project data.")
        return rows_to_df([])

    try:
        from mp_api.client import MPRester
        print("MP API IMPORT SUCCESS")
    except Exception as e:
       print("REAL IMPORT ERROR:", e)
       raise

    all_rows = []

    log.info("Connecting to Materials Project (API key present: %s)...", bool(api_key))

    try:
        with MPRester(api_key) as mpr:
            # Stable materials — broadest filter
            log.info("Fetching stable materials (target %d)...", TARGET)
            docs = mpr.materials.summary.search(
                is_stable=True,
                fields=MP_FIELDS,
                num_chunks=None,
            )

            for i, mat in enumerate(docs):
                if i >= TARGET:
                    break
                row = _parse_material(mat)
                if row:
                    all_rows.append(row)
                if (i + 1) % 1000 == 0:
                    log.info("  %d materials processed", i + 1)

    except Exception as exc:
        log.error("Materials Project fetch failed: %s", exc)

    df = rows_to_df(all_rows)
    path = save_raw(df, "materials_raw")
    log.info("Saved %d Materials Project rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")
