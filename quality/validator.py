"""
quality/validator.py
Data quality validator for the universal index.

Checks:
  - Schema completeness (all 10 columns present and non-empty)
  - Duplicate entity_ids
  - Domain validity
  - Description length distribution
  - Generic name detection (CID_XXXX, unnamed, etc.)
  - Tag presence
  - Key property fill rates per domain
  - Source coverage

Outputs: validation_report.json

Usage:
    from quality.validator import validate
    report = validate()

    python -m quality.validator
"""

import json
import logging
import re
from pathlib import Path
from typing import Any

import pandas as pd

from config.settings import settings

log = logging.getLogger("quality.validator")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

REPORT_PATH = settings.INDEX_DIR / "validation_report.json"

GENERIC_NAME_PATTERNS = [
    r"^CID_?\d+$",
    r"^CHEMBL\d+$",
    r"^Gene_\d+$",
    r"^Entity_\d+$",
    r"^Unknown$",
    r"^\s*$",
]
GENERIC_RE = re.compile("|".join(GENERIC_NAME_PATTERNS), re.IGNORECASE)


def _check_schema(df: pd.DataFrame) -> dict:
    """Check all required schema columns exist and have no nulls."""
    missing_cols = [c for c in settings.SCHEMA_COLS if c not in df.columns]
    null_counts  = {}
    if not missing_cols:
        for col in settings.SCHEMA_COLS:
            n_null = int(df[col].isna().sum())
            n_empty = int((df[col].astype(str).str.strip() == "").sum())
            if n_null > 0 or n_empty > 0:
                null_counts[col] = {"null": n_null, "empty": n_empty}

    return {
        "pass":          len(missing_cols) == 0 and not null_counts,
        "missing_cols":  missing_cols,
        "null_or_empty": null_counts,
    }


def _check_duplicates(df: pd.DataFrame) -> dict:
    """Check for duplicate entity_ids."""
    dup_mask = df["entity_id"].duplicated()
    n_dups   = int(dup_mask.sum())
    examples = df.loc[dup_mask, "entity_id"].head(10).tolist()
    return {
        "pass":        n_dups == 0,
        "duplicate_count": n_dups,
        "examples":    examples,
    }


def _check_domains(df: pd.DataFrame) -> dict:
    """Check all domain values are valid."""
    valid    = set(settings.DOMAINS)
    all_doms = set(df["domain"].unique())
    bad      = all_doms - valid
    counts   = df["domain"].value_counts().to_dict()
    return {
        "pass":       len(bad) == 0,
        "valid_domains":   sorted(all_doms & valid),
        "invalid_domains": sorted(bad),
        "counts":     counts,
    }


def _check_description_quality(df: pd.DataFrame) -> dict:
    """Distribution of description lengths."""
    lengths = df["description"].astype(str).str.len()
    too_short = int((lengths < 20).sum())
    return {
        "pass":         too_short == 0,
        "too_short_count": too_short,
        "median_len":   int(lengths.median()),
        "mean_len":     round(float(lengths.mean()), 1),
        "min_len":      int(lengths.min()),
        "max_len":      int(lengths.max()),
        "pct_over_100": round(100.0 * (lengths > 100).mean(), 1),
    }


def _check_generic_names(df: pd.DataFrame) -> dict:
    """Detect rows with placeholder names."""
    mask     = df["name"].astype(str).str.match(GENERIC_RE)
    n_bad    = int(mask.sum())
    examples = df.loc[mask, ["entity_id", "name", "source"]].head(20).to_dict("records")
    return {
        "pass":     n_bad == 0,
        "count":    n_bad,
        "pct":      round(100.0 * n_bad / len(df), 2) if len(df) else 0.0,
        "examples": examples,
    }


def _check_key_props(df: pd.DataFrame) -> dict:
    """Key property fill rate per domain."""
    results = {}
    for domain in settings.DOMAINS:
        sub = df[df["domain"] == domain]
        if sub.empty:
            continue
        fill = {}
        for k in ["key_prop_1", "key_prop_2", "key_prop_3"]:
            filled = (sub[k].astype(str).str.strip().isin(["", "None", "nan"]) == False).sum()
            fill[k] = round(100.0 * int(filled) / len(sub), 1)
        results[domain] = fill
    return {"pass": True, "fill_rates": results}


def _check_tags(df: pd.DataFrame) -> dict:
    """Check tag presence and average tag count."""
    missing_tags = int((df["tags"].astype(str).str.strip() == "").sum())
    avg_tags     = df["tags"].astype(str).apply(
        lambda t: len([x for x in t.split(",") if x.strip()])
    ).mean()
    return {
        "pass":          missing_tags == 0,
        "missing_count": missing_tags,
        "avg_tag_count": round(float(avg_tags), 1),
    }


def _check_source_coverage(df: pd.DataFrame) -> dict:
    """List all sources and their row counts."""
    src_counts = df["source"].value_counts().to_dict()
    expected = [
        "NIST", "NASA POWER", "UniProt", "PDB",
        "NCBI Gene", "Materials Project", "PubChem",
        "ChEMBL", "AgriStack/data.gov.in",
        "SoilGrids/ISRIC", "Bhuvan/ISRO",
    ]
    missing = [s for s in expected if s not in str(src_counts.keys())]
    return {
        "pass":          len(missing) == 0,
        "source_counts": src_counts,
        "missing_expected_sources": missing,
    }


# ── Main validator ────────────────────────────────────────────────────────────

def validate(
    index_path: Path | None = None,
    report_path: Path | None = None,
    fail_fast: bool = False,
) -> dict[str, Any]:
    """
    Validate the universal index and return a report dict.

    Args:
        index_path:  path to universal_index_final.parquet
        report_path: where to save validation_report.json
        fail_fast:   raise ValueError on first failure

    Returns:
        Full validation report dict.
    """
    index_path  = index_path  or settings.UNIVERSAL_INDEX
    report_path = report_path or REPORT_PATH

    if not index_path.exists():
        log.error("Index not found: %s — run build_index first.", index_path)
        return {"error": "index not found"}

    log.info("Loading index: %s ...", index_path)
    df = pd.read_parquet(index_path)
    # Ensure all columns are strings
    for col in settings.SCHEMA_COLS:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str)

    log.info("Validating %d rows...", len(df))

    checks = {
        "schema":        _check_schema(df),
        "duplicates":    _check_duplicates(df),
        "domains":       _check_domains(df),
        "descriptions":  _check_description_quality(df),
        "generic_names": _check_generic_names(df),
        "key_props":     _check_key_props(df),
        "tags":          _check_tags(df),
        "sources":       _check_source_coverage(df),
    }

    # Overall pass/fail
    all_pass  = all(v.get("pass", True) for v in checks.values())
    n_fail    = sum(1 for v in checks.values() if not v.get("pass", True))

    report: dict[str, Any] = {
        "index_path":    str(index_path),
        "total_rows":    len(df),
        "all_pass":      all_pass,
        "n_checks":      len(checks),
        "n_failed":      n_fail,
        "checks":        checks,
    }

    # Save report
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2))

    # Log summary
    status = "✓ PASS" if all_pass else f"✗ FAIL ({n_fail} checks failed)"
    log.info("Validation complete: %s", status)
    for name, result in checks.items():
        ok = result.get("pass", True)
        icon = "✓" if ok else "✗"
        log.info("  %s %-20s", icon, name)

    log.info("Report saved → %s", report_path)

    if fail_fast and not all_pass:
        raise ValueError(f"Validation failed: {n_fail} checks did not pass. See {report_path}")

    return report


if __name__ == "__main__":
    report = validate()
    print(f"\nValidation: {'PASS' if report['all_pass'] else 'FAIL'}")
    print(f"Total rows: {report['total_rows']:,}")
    print(f"Failed checks: {report['n_failed']}")
