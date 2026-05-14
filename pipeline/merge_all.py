"""
pipeline/merge_all.py
Merges all raw source parquet files into one:
    data/processed/universal_merged.parquet

Steps:
  1. Load each raw/*.parquet file
  2. Validate + enforce universal 10-field schema
  3. Deduplicate on entity_id
  4. Log per-domain stats
  5. Save to processed/universal_merged.parquet

Usage:
    from pipeline.merge_all import merge
    df = merge()
    
    # or direct run:
    python -m pipeline.merge_all
"""

import logging
from pathlib import Path

import pandas as pd

from config.settings import settings

log = logging.getLogger("pipeline.merge_all")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

OUT_PATH = settings.PROCESSED_DIR / "universal_merged.parquet"


def _load_raw_file(path: Path) -> pd.DataFrame | None:
    """Load one parquet, enforce schema, return None on failure."""
    try:
        df = pd.read_parquet(path)
    except Exception as exc:
        log.warning("Cannot read %s: %s", path.name, exc)
        return None

    # Add any missing schema columns as empty string
    for col in settings.SCHEMA_COLS:
        if col not in df.columns:
            df[col] = ""

    # Keep only schema columns, cast to str
    df = df[settings.SCHEMA_COLS].copy()
    for col in settings.SCHEMA_COLS:
        df[col] = df[col].fillna("").astype(str)

    # Drop rows with empty entity_id or name
    df = df[df["entity_id"].str.strip() != ""]
    df = df[df["name"].str.strip()      != ""]

    return df


def merge(raw_dir: Path | None = None,
          out_path: Path | None = None) -> pd.DataFrame:
    """
    Merge all raw parquet files.

    Args:
        raw_dir:  override raw data directory (default: settings.RAW_DIR)
        out_path: override output path (default: settings.PROCESSED_DIR/universal_merged.parquet)

    Returns:
        Merged, deduplicated DataFrame.
    """
    raw_dir  = raw_dir  or settings.RAW_DIR
    out_path = out_path or OUT_PATH

    settings.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    parquet_files = sorted(raw_dir.glob("*.parquet"))
    if not parquet_files:
        log.error("No parquet files found in %s", raw_dir)
        return pd.DataFrame(columns=settings.SCHEMA_COLS)

    log.info("Found %d raw parquet files in %s", len(parquet_files), raw_dir)

    frames: list[pd.DataFrame] = []
    per_source_stats: dict[str, int] = {}

    for path in parquet_files:
        df = _load_raw_file(path)
        if df is None or df.empty:
            log.warning("Skipping empty/invalid file: %s", path.name)
            continue
        per_source_stats[path.stem] = len(df)
        frames.append(df)
        log.info("  Loaded %-40s %7d rows", path.name, len(df))

    if not frames:
        log.error("No valid frames to merge.")
        return pd.DataFrame(columns=settings.SCHEMA_COLS)

    # Concatenate
    combined = pd.concat(frames, ignore_index=True)
    log.info("Combined total (before dedup): %d rows", len(combined))

    # Deduplicate — keep first occurrence (highest-quality sources loaded first alphabetically)
    combined = combined.drop_duplicates(subset=["entity_id"], keep="first")
    log.info("After deduplication: %d rows", len(combined))

    # Validate domain column
    valid_domains = set(settings.DOMAINS)
    bad_domain_mask = ~combined["domain"].isin(valid_domains)
    if bad_domain_mask.any():
        n_bad = bad_domain_mask.sum()
        log.warning("%d rows have unrecognised domain — setting to 'physics'", n_bad)
        combined.loc[bad_domain_mask, "domain"] = "physics"

    # Sort for deterministic output
    combined = combined.sort_values(["domain", "source", "entity_id"]).reset_index(drop=True)

    # Save
    combined.to_parquet(out_path, index=False)
    log.info("Saved universal_merged.parquet → %s  (%d rows)", out_path, len(combined))

    # Domain breakdown
    log.info("\n── Domain breakdown ────────────────────")
    for domain, count in combined["domain"].value_counts().items():
        log.info("  %-25s %8d rows", domain, count)
    log.info("  %-25s %8d rows", "TOTAL", len(combined))

    # Source breakdown
    log.info("\n── Source breakdown ────────────────────")
    for src, count in combined["source"].value_counts().head(20).items():
        log.info("  %-35s %8d rows", src, count)

    return combined


if __name__ == "__main__":
    df = merge()
    print(f"\nMerge complete: {len(df):,} rows")
    print(df.groupby("domain")["entity_id"].count().to_string())
