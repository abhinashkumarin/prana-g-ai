"""
pipeline/build_index.py
Builds the final universal DuckDB index from universal_merged.parquet.

Steps:
  1. Load universal_merged.parquet
  2. Clean / normalise all text fields
  3. Add computed columns (word_count, has_key_props, quality_score)
  4. Write universal_index_final.parquet
  5. Register as DuckDB table prana_g.duckdb for sub-2s queries

Usage:
    from pipeline.build_index import build
    df = build()

    python -m pipeline.build_index
"""

import logging
import re

import duckdb
import pandas as pd

from config.settings import settings

log = logging.getLogger("pipeline.build_index")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

MERGED_PATH = settings.PROCESSED_DIR / "universal_merged.parquet"
FINAL_PATH  = settings.UNIVERSAL_INDEX


# ── Cleaning helpers ──────────────────────────────────────────────────────────

def _clean_text(s: str) -> str:
    """Strip extra whitespace and common artefacts."""
    if not s:
        return ""
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace("\x00", "")          # null bytes
    return s


def _quality_score(row: pd.Series) -> float:
    """
    0–1 quality score for a row.
    Factors: description length, key_props filled, tags filled.
    """
    score = 0.0
    desc_len = len(str(row.get("description", "")))
    if desc_len > 200:
        score += 0.4
    elif desc_len > 80:
        score += 0.2
    elif desc_len > 10:
        score += 0.1

    # Key props
    filled = sum(
        1 for k in ["key_prop_1", "key_prop_2", "key_prop_3"]
        if str(row.get(k, "")).strip() not in ("", "None", "nan")
    )
    score += filled * 0.15          # up to 0.45

    # Tags
    if str(row.get("tags", "")).strip():
        score += 0.15

    return round(min(score, 1.0), 3)


def build(merged_path=None, final_path=None) -> pd.DataFrame:
    """
    Build the universal index.

    Args:
        merged_path: path to universal_merged.parquet (default: settings)
        final_path:  output path for universal_index_final.parquet (default: settings)

    Returns:
        Final cleaned DataFrame.
    """
    merged_path = merged_path or MERGED_PATH
    final_path  = final_path  or FINAL_PATH

    if not merged_path.exists():
        log.error("Merged file not found: %s  — run merge_all first.", merged_path)
        return pd.DataFrame(columns=settings.SCHEMA_COLS)

    settings.INDEX_DIR.mkdir(parents=True, exist_ok=True)

    log.info("Loading %s ...", merged_path)
    df = pd.read_parquet(merged_path)
    log.info("Loaded %d rows", len(df))

    # ── 1. Clean text fields ──────────────────────────────────────────────────
    text_cols = ["name", "description", "key_prop_1", "key_prop_2", "key_prop_3", "tags"]
    for col in text_cols:
        df[col] = df[col].fillna("").astype(str).apply(_clean_text)

    # ── 2. Remove obviously broken rows ──────────────────────────────────────
    before = len(df)
    df = df[df["name"].str.len() >= 2]
    df = df[df["description"].str.len() >= 10]
    df = df[df["entity_id"].str.strip() != ""]
    log.info("Dropped %d broken rows (name/desc/id too short)", before - len(df))

    # ── 3. Add computed columns ───────────────────────────────────────────────
    df["description_word_count"] = df["description"].str.split().str.len()
    df["props_filled"]           = (
        (df["key_prop_1"].str.strip() != "").astype(int) +
        (df["key_prop_2"].str.strip() != "").astype(int) +
        (df["key_prop_3"].str.strip() != "").astype(int)
    )
    df["quality_score"] = df.apply(_quality_score, axis=1)
    df["tag_count"]     = df["tags"].apply(lambda t: len([x for x in t.split(",") if x.strip()]))

    # ── 4. Final dedup & sort ─────────────────────────────────────────────────
    df = df.drop_duplicates(subset=["entity_id"], keep="first")
    df = df.sort_values(["domain", "quality_score"], ascending=[True, False]).reset_index(drop=True)

    # ── 5. Save final parquet ─────────────────────────────────────────────────
    df.to_parquet(final_path, index=False)
    log.info("Saved universal_index_final.parquet → %s  (%d rows)", final_path, len(df))

    # ── 6. Register in DuckDB ─────────────────────────────────────────────────
    db_path = settings.DUCKDB_FILE
    try:
        con = duckdb.connect(str(db_path))
        con.execute("DROP TABLE IF EXISTS universal_index")
        con.execute(f"""
            CREATE TABLE universal_index AS
            SELECT * FROM read_parquet('{final_path}')
        """)
        con.execute("CREATE INDEX IF NOT EXISTS idx_domain ON universal_index(domain)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_source ON universal_index(source)")

        count = con.execute("SELECT COUNT(*) FROM universal_index").fetchone()[0]
        con.close()
        log.info("DuckDB registered: %s  (%d rows)", db_path, count)
    except Exception as exc:
        log.warning("DuckDB registration failed: %s", exc)

    # ── 7. Stats ──────────────────────────────────────────────────────────────
    log.info("\n── Domain breakdown ────────────────────────────")
    for domain, cnt in df["domain"].value_counts().items():
        avg_q = df[df["domain"] == domain]["quality_score"].mean()
        log.info("  %-20s  %8d rows  avg_quality=%.2f", domain, cnt, avg_q)
    log.info("  %-20s  %8d rows", "TOTAL", len(df))

    return df


if __name__ == "__main__":
    df = build()
    print(f"\nIndex built: {len(df):,} rows")
    print(df[["domain", "source", "quality_score"]].groupby(
        ["domain", "source"]
    )["quality_score"].agg(["count", "mean"]).to_string())
