"""
pipeline/build_cache.py
Builds the surrogate property cache from the universal index.

The cache pre-aggregates:
  - Material properties (band gap, formation energy, spacegroup)
  - Chemistry properties (MW, LogP, SMILES)
  - Physics constants and element properties
  - Environment climate summaries

Enables <10ms property lookups without hitting the full index.

Output: data/index/cache.parquet  +  optional Redis population

Usage:
    from pipeline.build_cache import build_cache
    build_cache()

    python -m pipeline.build_cache
"""

import json
import logging
from pathlib import Path

import pandas as pd

from config.settings import settings

log = logging.getLogger("pipeline.build_cache")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

FINAL_PATH  = settings.UNIVERSAL_INDEX
CACHE_PATH  = settings.CACHE_FILE
STATS_PATH  = settings.INDEX_DIR / "cache_stats.json"


# ── Cache builders per domain ─────────────────────────────────────────────────

def _build_materials_cache(df: pd.DataFrame) -> pd.DataFrame:
    """
    Materials cache: entity_id, formula, band_gap, formation_energy, spacegroup, density.
    Only rows where key_prop_1 (formation energy) is a valid number.
    """
    mat = df[df["domain"] == "materials"].copy()
    mat = mat[mat["key_prop_1"].str.strip() != ""]

    # Try to extract numeric formation energy
    def to_float_safe(s):
        try:
            return float(str(s).strip())
        except (ValueError, TypeError):
            return None

    mat["_fe"] = mat["key_prop_1"].apply(to_float_safe)
    mat = mat.dropna(subset=["_fe"])

    cache_rows = []
    for _, row in mat.iterrows():
        cache_rows.append({
            "cache_key":   f"mat:prop:{row['entity_id']}",
            "entity_id":   row["entity_id"],
            "domain":      "materials",
            "name":        row["name"],
            "prop_type":   "material_properties",
            "value_json":  json.dumps({
                "formation_energy_eV_atom": row["key_prop_1"],
                "band_gap_eV":              row["key_prop_2"],
                "spacegroup":               row["key_prop_3"],
                "source":                   row["source"],
            }),
            "search_text": f"{row['name']} {row['key_prop_1']} {row['key_prop_2']} {row['tags']}",
        })
    log.info("  Materials cache rows: %d", len(cache_rows))
    return pd.DataFrame(cache_rows)


def _build_chemistry_cache(df: pd.DataFrame) -> pd.DataFrame:
    """Chemistry cache: MW, LogP, SMILES for fast property lookup."""
    chem = df[df["domain"] == "chemistry"].copy()
    chem = chem[chem["key_prop_1"].str.strip() != ""]   # MW must be present

    cache_rows = []
    for _, row in chem.iterrows():
        cache_rows.append({
            "cache_key":  f"chem:prop:{row['entity_id']}",
            "entity_id":  row["entity_id"],
            "domain":     "chemistry",
            "name":       row["name"],
            "prop_type":  "chemical_properties",
            "value_json": json.dumps({
                "molecular_weight_Da": row["key_prop_1"],
                "logP":                row["key_prop_2"],
                "smiles":              row["key_prop_3"][:100],
                "source":              row["source"],
            }),
            "search_text": f"{row['name']} {row['key_prop_1']} {row['key_prop_2']} {row['tags']}",
        })
    log.info("  Chemistry cache rows: %d", len(cache_rows))
    return pd.DataFrame(cache_rows)


def _build_physics_cache(df: pd.DataFrame) -> pd.DataFrame:
    """Physics cache: element properties (mp, bp, density) + constants."""
    phys = df[df["domain"] == "physics"].copy()

    cache_rows = []
    for _, row in phys.iterrows():
        cache_rows.append({
            "cache_key":  f"phys:prop:{row['entity_id']}",
            "entity_id":  row["entity_id"],
            "domain":     "physics",
            "name":       row["name"],
            "prop_type":  "physics_properties",
            "value_json": json.dumps({
                "atomic_weight_u":     row["key_prop_1"],
                "melting_point_K":     row["key_prop_2"],
                "boiling_point_K":     row["key_prop_3"],
                "source":              row["source"],
            }),
            "search_text": f"{row['name']} {row['key_prop_1']} {row['key_prop_2']} {row['tags']}",
        })
    log.info("  Physics cache rows: %d", len(cache_rows))
    return pd.DataFrame(cache_rows)


def _build_biology_cache(df: pd.DataFrame) -> pd.DataFrame:
    """Biology cache: gene name, organism, chromosome / protein length."""
    bio = df[df["domain"] == "biology"].copy()

    cache_rows = []
    for _, row in bio.iterrows():
        cache_rows.append({
            "cache_key":  f"bio:prop:{row['entity_id']}",
            "entity_id":  row["entity_id"],
            "domain":     "biology",
            "name":       row["name"],
            "prop_type":  "biology_properties",
            "value_json": json.dumps({
                "gene_or_identifier": row["key_prop_1"],
                "organism":           row["key_prop_2"],
                "chromosome_or_len":  row["key_prop_3"],
                "source":             row["source"],
            }),
            "search_text": f"{row['name']} {row['key_prop_1']} {row['key_prop_2']} {row['tags']}",
        })
    log.info("  Biology cache rows: %d", len(cache_rows))
    return pd.DataFrame(cache_rows)


def _build_environment_cache(df: pd.DataFrame) -> pd.DataFrame:
    """Environment cache: soil pH, climate temp, precipitation."""
    env = df[df["domain"] == "environment"].copy()

    cache_rows = []
    for _, row in env.iterrows():
        cache_rows.append({
            "cache_key":  f"env:prop:{row['entity_id']}",
            "entity_id":  row["entity_id"],
            "domain":     "environment",
            "name":       row["name"],
            "prop_type":  "environment_properties",
            "value_json": json.dumps({
                "primary_value":   row["key_prop_1"],
                "secondary_value": row["key_prop_2"],
                "tertiary_value":  row["key_prop_3"],
                "source":          row["source"],
            }),
            "search_text": f"{row['name']} {row['key_prop_1']} {row['key_prop_2']} {row['tags']}",
        })
    log.info("  Environment cache rows: %d", len(cache_rows))
    return pd.DataFrame(cache_rows)


# ── Redis helper (optional) ───────────────────────────────────────────────────

def _populate_redis(cache_df: pd.DataFrame):
    """Optionally push high-priority cache entries to Redis for <1ms access."""
    try:
        import redis
        r = redis.Redis(host="localhost", port=6379, db=0, socket_connect_timeout=2)
        r.ping()
    except Exception:
        log.info("Redis not available — skipping Redis population (parquet cache will be used).")
        return

    pushed = 0
    for _, row in cache_df.iterrows():
        try:
            r.set(row["cache_key"], row["value_json"], ex=86400 * 7)   # TTL 7 days
            pushed += 1
        except Exception:
            pass

    log.info("Pushed %d entries to Redis.", pushed)


# ── Main ──────────────────────────────────────────────────────────────────────

def build_cache(
    index_path: Path | None = None,
    cache_path: Path | None = None,
    populate_redis: bool = True,
) -> pd.DataFrame:
    """
    Build the surrogate property cache.

    Args:
        index_path:      path to universal_index_final.parquet
        cache_path:      output path for cache.parquet
        populate_redis:  if True, also push to Redis (if available)

    Returns:
        Cache DataFrame.
    """
    index_path = index_path or FINAL_PATH
    cache_path = cache_path or CACHE_PATH

    if not index_path.exists():
        log.error("Index not found: %s — run build_index first.", index_path)
        return pd.DataFrame()

    log.info("Loading index: %s ...", index_path)
    df = pd.read_parquet(index_path)
    log.info("Loaded %d rows across %d domains", len(df), df["domain"].nunique())

    # Build per-domain caches
    builders = [
        _build_materials_cache,
        _build_chemistry_cache,
        _build_physics_cache,
        _build_biology_cache,
        _build_environment_cache,
    ]

    frames = []
    for builder in builders:
        try:
            part = builder(df)
            if not part.empty:
                frames.append(part)
        except Exception as exc:
            log.warning("Cache builder %s failed: %s", builder.__name__, exc)

    if not frames:
        log.error("No cache frames built.")
        return pd.DataFrame()

    cache_df = pd.concat(frames, ignore_index=True)
    cache_df = cache_df.drop_duplicates(subset=["cache_key"])

    # Save
    settings.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    cache_df.to_parquet(cache_path, index=False)
    log.info("Saved cache.parquet → %s  (%d entries)", cache_path, len(cache_df))

    # Stats
    stats = {
        "total_entries":    int(len(cache_df)),
        "by_domain":        cache_df["domain"].value_counts().to_dict(),
        "by_prop_type":     cache_df["prop_type"].value_counts().to_dict(),
    }
    STATS_PATH.write_text(json.dumps(stats, indent=2))
    log.info("Cache stats saved → %s", STATS_PATH)

    # Domain breakdown
    log.info("\n── Cache breakdown ─────────────────────────────")
    for domain, cnt in cache_df["domain"].value_counts().items():
        log.info("  %-20s  %8d entries", domain, cnt)
    log.info("  %-20s  %8d entries", "TOTAL", len(cache_df))

    # Optionally push to Redis
    if populate_redis:
        _populate_redis(cache_df)

    return cache_df


if __name__ == "__main__":
    df = build_cache()
    print(f"\nCache built: {len(df):,} entries")
