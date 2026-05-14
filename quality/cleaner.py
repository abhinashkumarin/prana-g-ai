"""
quality/cleaner.py
Automatically fixes common data quality issues in the universal index.

Fixes applied:
  1. Generic CID_XXXX names → real IUPAC names from PubChem
  2. Empty descriptions → generated from name + key_props
  3. Missing domain → inferred from source
  4. Invalid escape sequences in text fields → stripped
  5. Duplicate entity_ids → keep highest quality_score row
  6. Tags normalisation → lowercase, deduplicated

Usage:
    from quality.cleaner import clean
    df_clean = clean()

    python -m quality.cleaner
"""

import logging
import re
import time
from pathlib import Path

import pandas as pd
import requests

from config.settings import settings

log = logging.getLogger("quality.cleaner")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

FINAL_PATH  = settings.UNIVERSAL_INDEX
PUGREST_URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/property/IUPACName,PreferredCompoundName,MolecularFormula/JSON"
CID_PATTERN = re.compile(r"^CID_?(\d+)$", re.IGNORECASE)

# Source → domain inference map
SOURCE_DOMAIN_MAP = {
    "UniProt":                 "biology",
    "PDB":                     "biology",
    "NCBI Gene":               "biology",
    "GenBank":                 "biology",
    "Materials Project":       "materials",
    "AFLOW":                   "materials",
    "OQMD":                    "materials",
    "PubChem":                 "chemistry",
    "ChEMBL":                  "chemistry",
    "ZINC20":                  "chemistry",
    "NIST":                    "physics",
    "NASA POWER":              "environment",
    "AgriStack/data.gov.in":   "environment",
    "SoilGrids/ISRIC":         "environment",
    "Bhuvan/ISRO":             "environment",
    "IMD/Open-Meteo":          "environment",
}


# ── Individual fixers ─────────────────────────────────────────────────────────

def fix_generic_names(df: pd.DataFrame, max_lookups: int = 200) -> pd.DataFrame:
    """Replace CID_XXXX names with real IUPAC names from PubChem."""
    mask = df["name"].astype(str).str.match(CID_PATTERN)
    n    = int(mask.sum())
    if n == 0:
        log.info("fix_generic_names: no CID_XXXX names found.")
        return df

    log.info("fix_generic_names: found %d generic names — resolving up to %d...", n, max_lookups)

    fixed = 0
    for idx in df[mask].index[:max_lookups]:
        name = str(df.at[idx, "name"])
        m    = CID_PATTERN.match(name)
        if not m:
            continue

        cid = m.group(1)
        url = PUGREST_URL.format(cid=cid)

        real_name = None
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=12)
                if r.status_code == 404:
                    break
                r.raise_for_status()
                props     = r.json()["PropertyTable"]["Properties"][0]
                real_name = (props.get("IUPACName")
                             or props.get("PreferredCompoundName")
                             or props.get("MolecularFormula"))
                break
            except Exception:
                time.sleep(1.2 ** attempt)

        if real_name:
            df.at[idx, "name"]        = str(real_name)[:200]
            df.at[idx, "description"] = str(df.at[idx, "description"]).replace(name, real_name, 1)
            fixed += 1

        time.sleep(0.22)

    log.info("fix_generic_names: fixed %d/%d generic names.", fixed, min(n, max_lookups))
    return df


def fix_empty_descriptions(df: pd.DataFrame) -> pd.DataFrame:
    """Generate minimal descriptions for rows where description is missing."""
    mask = df["description"].astype(str).str.strip().isin(["", "None", "nan"])
    n    = int(mask.sum())
    if n == 0:
        log.info("fix_empty_descriptions: none found.")
        return df

    log.info("fix_empty_descriptions: generating descriptions for %d rows...", n)

    for idx in df[mask].index:
        row  = df.loc[idx]
        name = str(row["name"])
        src  = str(row["source"])
        dom  = str(row["domain"])
        p1   = str(row["key_prop_1"])
        p2   = str(row["key_prop_2"])
        p3   = str(row["key_prop_3"])

        props_str = ""
        if p1 and p1 not in ("", "None", "nan"):
            props_str += f" Property 1: {p1}."
        if p2 and p2 not in ("", "None", "nan"):
            props_str += f" Property 2: {p2}."
        if p3 and p3 not in ("", "None", "nan"):
            props_str += f" Property 3: {p3}."

        df.at[idx, "description"] = (
            f"{name} — {dom} entity from {src}.{props_str}"
        ).strip()

    log.info("fix_empty_descriptions: done.")
    return df


def fix_missing_domains(df: pd.DataFrame) -> pd.DataFrame:
    """Infer domain from source when domain is missing or invalid."""
    valid   = set(settings.DOMAINS)
    bad_mask = ~df["domain"].isin(valid)
    n        = int(bad_mask.sum())
    if n == 0:
        log.info("fix_missing_domains: all domains valid.")
        return df

    log.info("fix_missing_domains: fixing %d rows...", n)

    for idx in df[bad_mask].index:
        src    = str(df.at[idx, "source"])
        domain = SOURCE_DOMAIN_MAP.get(src)
        if domain:
            df.at[idx, "domain"] = domain
        else:
            df.at[idx, "domain"] = "physics"   # safe default

    log.info("fix_missing_domains: done.")
    return df


def fix_tags(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise tags: lowercase, strip, deduplicate, ensure domain tag present."""
    def normalise(tags_str: str, domain: str) -> str:
        tags = [t.strip().lower() for t in str(tags_str).split(",") if t.strip()]
        # Add domain tag if missing
        if domain and domain not in tags:
            tags.insert(0, domain)
        # Deduplicate preserving order
        seen: set[str] = set()
        result = []
        for t in tags:
            if t not in seen:
                seen.add(t)
                result.append(t)
        return ",".join(result)

    df["tags"] = df.apply(lambda r: normalise(r["tags"], r["domain"]), axis=1)
    log.info("fix_tags: normalised all tag columns.")
    return df


def fix_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the highest quality_score row for each entity_id."""
    n_before = len(df)
    if "quality_score" in df.columns:
        df = df.sort_values("quality_score", ascending=False)
    df = df.drop_duplicates(subset=["entity_id"], keep="first")
    n_removed = n_before - len(df)
    if n_removed:
        log.info("fix_duplicates: removed %d duplicate rows.", n_removed)
    else:
        log.info("fix_duplicates: no duplicates found.")
    return df


def fix_text_artefacts(df: pd.DataFrame) -> pd.DataFrame:
    """Strip null bytes, control characters, and excess whitespace from text fields."""
    TEXT_COLS = ["name", "description", "key_prop_1", "key_prop_2", "key_prop_3", "tags"]
    for col in TEXT_COLS:
        df[col] = (
            df[col]
            .astype(str)
            .str.replace(r"\x00", "", regex=False)
            .str.replace(r"[\x01-\x08\x0b\x0c\x0e-\x1f]", "", regex=True)
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )
    log.info("fix_text_artefacts: cleaned text fields.")
    return df


# ── Main cleaner ──────────────────────────────────────────────────────────────

def clean(
    index_path:  Path | None = None,
    output_path: Path | None = None,
    fix_cids:    bool = True,
    max_cid_lookups: int = 200,
) -> pd.DataFrame:
    """
    Apply all quality fixes to the universal index and save.

    Args:
        index_path:      source parquet (default: universal_index_final.parquet)
        output_path:     output parquet (default: same as input — in-place)
        fix_cids:        resolve CID_XXXX names via PubChem API
        max_cid_lookups: max CID names to resolve (each takes ~250ms)

    Returns:
        Cleaned DataFrame.
    """
    index_path  = index_path  or FINAL_PATH
    output_path = output_path or FINAL_PATH

    if not index_path.exists():
        log.error("Index not found: %s — run build_index first.", index_path)
        return pd.DataFrame(columns=settings.SCHEMA_COLS)

    # Backup
    backup_path = index_path.with_suffix(".bak.parquet")
    import shutil
    shutil.copy(index_path, backup_path)
    log.info("Backup saved → %s", backup_path)

    log.info("Loading index: %s ...", index_path)
    df = pd.read_parquet(index_path)
    for col in settings.SCHEMA_COLS:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str)
    log.info("Loaded %d rows", len(df))

    # Apply fixes in order
    df = fix_text_artefacts(df)
    df = fix_duplicates(df)
    df = fix_missing_domains(df)
    df = fix_empty_descriptions(df)
    df = fix_tags(df)
    if fix_cids:
        df = fix_generic_names(df, max_cid_lookups)

    # Final sort
    df = df.sort_values(["domain", "entity_id"]).reset_index(drop=True)

    df.to_parquet(output_path, index=False)
    log.info("Cleaned index saved → %s  (%d rows)", output_path, len(df))

    return df


if __name__ == "__main__":
    df = clean()
    print(f"\nCleaning complete: {len(df):,} rows")
