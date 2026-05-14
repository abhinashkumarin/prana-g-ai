"""
surrogate_cache.py
Standalone surrogate property cache — wraps pipeline/build_cache.py
with a CLI for building, querying, and reporting.

Usage:
    # Build cache from index
    python surrogate_cache.py --build

    # Query cache by entity_id
    python surrogate_cache.py --get mp_mp-1234

    # Query cache by name keyword
    python surrogate_cache.py --search "titanium dioxide"

    # Show stats
    python surrogate_cache.py --stats

    # Export top N entries as JSON
    python surrogate_cache.py --export 100
"""

import argparse
import json
import logging
import time
from pathlib import Path

import pandas as pd

from config.settings import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
)
log = logging.getLogger("surrogate_cache")

CACHE_PATH = settings.CACHE_FILE


# ── Build ─────────────────────────────────────────────────────────────────────

def cmd_build():
    """Rebuild the full surrogate cache from the universal index."""
    from pipeline.build_cache import build_cache
    log.info("Building surrogate cache...")
    t0 = time.time()
    df = build_cache(populate_redis=True)
    elapsed = round(time.time() - t0, 1)
    log.info("Cache built: %d entries in %.1fs → %s", len(df), elapsed, CACHE_PATH)
    return df


# ── Query ─────────────────────────────────────────────────────────────────────

def _load_cache() -> pd.DataFrame:
    if not CACHE_PATH.exists():
        log.error("Cache not found: %s — run with --build first.", CACHE_PATH)
        return pd.DataFrame()
    return pd.read_parquet(CACHE_PATH)


def cmd_get(entity_id: str):
    """Look up one entity by its entity_id in the cache."""
    df = _load_cache()
    if df.empty:
        return None

    t0  = time.perf_counter()
    hit = df[df["entity_id"] == entity_id]
    ms  = round((time.perf_counter() - t0) * 1000, 2)

    if hit.empty:
        log.warning("entity_id '%s' not found in cache.", entity_id)
        return None

    row  = hit.iloc[0]
    data = {
        "entity_id":  row["entity_id"],
        "domain":     row["domain"],
        "name":       row["name"],
        "prop_type":  row["prop_type"],
        "properties": json.loads(row["value_json"]),
        "lookup_ms":  ms,
    }
    print(json.dumps(data, indent=2))
    log.info("Cache hit in %.2f ms", ms)
    return data


def cmd_search(keyword: str, n: int = 20):
    """Search cache by keyword in name or search_text."""
    df = _load_cache()
    if df.empty:
        return []

    t0   = time.perf_counter()
    kw   = keyword.lower()
    mask = (
        df["name"].str.lower().str.contains(kw, na=False) |
        df["search_text"].str.lower().str.contains(kw, na=False)
    )
    hits = df[mask].head(n)
    ms   = round((time.perf_counter() - t0) * 1000, 2)

    results = []
    for _, row in hits.iterrows():
        results.append({
            "entity_id":  row["entity_id"],
            "domain":     row["domain"],
            "name":       row["name"],
            "properties": json.loads(row["value_json"]),
        })

    print(json.dumps(results, indent=2))
    log.info("Found %d results for '%s' in %.2f ms", len(results), keyword, ms)
    return results


# ── Stats ─────────────────────────────────────────────────────────────────────

def cmd_stats():
    """Print cache statistics."""
    df = _load_cache()
    if df.empty:
        return

    stats = {
        "total_entries": len(df),
        "by_domain":     df["domain"].value_counts().to_dict(),
        "by_prop_type":  df["prop_type"].value_counts().to_dict(),
        "cache_size_mb": round(CACHE_PATH.stat().st_size / 1_048_576, 2),
        "cache_path":    str(CACHE_PATH),
    }

    # Benchmark: 100 random lookups
    sample_ids = df["entity_id"].sample(min(100, len(df))).tolist()
    t0 = time.perf_counter()
    for eid in sample_ids:
        _ = df[df["entity_id"] == eid]
    elapsed_ms = (time.perf_counter() - t0) * 1000
    stats["avg_lookup_ms_parquet"] = round(elapsed_ms / len(sample_ids), 3)

    print(json.dumps(stats, indent=2))
    return stats


# ── Export ────────────────────────────────────────────────────────────────────

def cmd_export(n: int, out_file: str = "cache_export.json"):
    """Export top N cache entries as a JSON file."""
    df = _load_cache()
    if df.empty:
        return

    sample = df.head(n)
    records = []
    for _, row in sample.iterrows():
        records.append({
            "entity_id":  row["entity_id"],
            "domain":     row["domain"],
            "name":       row["name"],
            "prop_type":  row["prop_type"],
            "properties": json.loads(row["value_json"]),
        })

    out_path = Path(out_file)
    out_path.write_text(json.dumps(records, indent=2))
    log.info("Exported %d entries → %s", len(records), out_path)


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="PRANA-G Surrogate Cache Manager")
    p.add_argument("--build",   action="store_true",  help="Rebuild cache from index")
    p.add_argument("--get",     type=str, metavar="ENTITY_ID", help="Look up one entity")
    p.add_argument("--search",  type=str, metavar="KEYWORD",   help="Search by keyword")
    p.add_argument("--stats",   action="store_true",  help="Show cache statistics")
    p.add_argument("--export",  type=int, metavar="N",         help="Export top N entries to JSON")
    p.add_argument("--out",     type=str, default="cache_export.json", help="Export output file")
    args = p.parse_args()

    if args.build:
        cmd_build()
    elif args.get:
        cmd_get(args.get)
    elif args.search:
        cmd_search(args.search)
    elif args.stats:
        cmd_stats()
    elif args.export:
        cmd_export(args.export, args.out)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
