"""
pipeline/run_pipeline.py
Master pipeline orchestrator — runs all steps in the correct order.

Steps:
  1. Ingestion  — fetch all sources (optional, --skip-ingest to skip)
  2. Merge      — merge all raw parquets into universal_merged.parquet
  3. Build      — clean + index → universal_index_final.parquet + DuckDB
  4. Embed      — generate ChromaDB vector embeddings
  5. Cache      — build surrogate property cache

Usage:
    # Full run (ingest + build + embed + cache):
    python -m pipeline.run_pipeline

    # Skip ingestion (data already in raw/):
    python -m pipeline.run_pipeline --skip-ingest

    # Skip embedding (quick rebuild):
    python -m pipeline.run_pipeline --skip-ingest --skip-embed
"""

import argparse
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from config.settings import settings

log = logging.getLogger("pipeline.run_pipeline")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(
                settings.LOG_DIR / "pipeline_run.log",
                encoding="utf-8",
            ),
        ],
    )


# ── Individual step runners ───────────────────────────────────────────────────

def step_ingest() -> dict:
    """Run all ingestion modules in parallel-friendly order."""
    from ingestion import (
        nist_ingestion, nasa_power_ingestion,
        uniprot_ingestion, pdb_ingestion, ncbi_gene_ingestion,
        materials_ingestion, pubchem_ingestion, chembl_ingestion,
        agristack_ingestion, bhuvan_ingestion, soilgrids_ingestion,
    )

    MODULES = [
        ("NIST Elements + Thermo",   nist_ingestion),
        ("NASA POWER Climate",        nasa_power_ingestion),
        ("UniProt Proteins",          uniprot_ingestion),
        ("PDB Structures",            pdb_ingestion),
        ("NCBI Gene",                 ncbi_gene_ingestion),
        ("Materials Project",         materials_ingestion),
        ("PubChem Compounds",         pubchem_ingestion),
        ("ChEMBL Bioactives",         chembl_ingestion),
        ("AgriStack India",           agristack_ingestion),
        ("Bhuvan/SoilGrids Soil",     bhuvan_ingestion),
        ("SoilGrids Full Grid",       soilgrids_ingestion),
    ]

    results = {}
    for label, module in MODULES:
        log.info("── Ingesting: %s ──────────────────────────────", label)
        t0 = time.time()
        try:
            df = module.fetch()
            elapsed = time.time() - t0
            results[label] = {"rows": len(df), "elapsed_s": round(elapsed, 1), "ok": True}
            log.info("  ✓ %s — %d rows in %.1fs", label, len(df), elapsed)
        except Exception as exc:
            elapsed = time.time() - t0
            results[label] = {"rows": 0, "elapsed_s": round(elapsed, 1), "ok": False, "error": str(exc)}
            log.error("  ✗ %s — FAILED: %s", label, exc)

    return results


def step_merge() -> dict:
    from pipeline.merge_all import merge
    t0 = time.time()
    df = merge()
    return {"rows": len(df), "elapsed_s": round(time.time() - t0, 1), "ok": not df.empty}


def step_build() -> dict:
    from pipeline.build_index import build
    t0 = time.time()
    df = build()
    return {"rows": len(df), "elapsed_s": round(time.time() - t0, 1), "ok": not df.empty}


def step_embed() -> dict:
    from pipeline.generate_embeddings import generate
    t0 = time.time()
    n  = generate()
    return {"embedded": n, "elapsed_s": round(time.time() - t0, 1), "ok": True}


def step_cache() -> dict:
    from pipeline.build_cache import build_cache
    t0  = time.time()
    df  = build_cache()
    return {"entries": len(df), "elapsed_s": round(time.time() - t0, 1), "ok": not df.empty}


# ── Main orchestrator ─────────────────────────────────────────────────────────

def run(
    skip_ingest: bool = False,
    skip_embed:  bool = False,
    skip_cache:  bool = False,
) -> dict:
    """
    Run the full pipeline.

    Args:
        skip_ingest: skip data fetching (use existing raw/*.parquet)
        skip_embed:  skip ChromaDB embedding generation
        skip_cache:  skip surrogate cache build

    Returns:
        Summary dict with per-step results and total stats.
    """
    run_start = datetime.now(timezone.utc)
    log.info("════════════════════════════════════════════════════")
    log.info("  PRANA-G Data Curator — Full Pipeline Run")
    log.info("  Started: %s", run_start.isoformat())
    log.info("════════════════════════════════════════════════════")

    summary: dict = {
        "run_start": run_start.isoformat(),
        "steps": {},
    }

    # Step 1: Ingest
    if not skip_ingest:
        log.info("\n════ STEP 1: INGESTION ════")
        results = step_ingest()
        summary["steps"]["ingest"] = results
        ok_count  = sum(1 for v in results.values() if v.get("ok"))
        total_rows = sum(v.get("rows", 0) for v in results.values())
        log.info("Ingestion done: %d/%d sources OK, %d total rows",
                 ok_count, len(results), total_rows)
    else:
        log.info("STEP 1: INGESTION — skipped")
        summary["steps"]["ingest"] = {"skipped": True}

    # Step 2: Merge
    log.info("\n════ STEP 2: MERGE ════")
    merge_result = step_merge()
    summary["steps"]["merge"] = merge_result
    if not merge_result["ok"]:
        log.error("Merge failed — stopping pipeline.")
        summary["status"] = "FAILED at merge"
        return summary
    log.info("Merge done: %d rows", merge_result["rows"])

    # Step 3: Build Index
    log.info("\n════ STEP 3: BUILD INDEX ════")
    build_result = step_build()
    summary["steps"]["build"] = build_result
    if not build_result["ok"]:
        log.error("Build index failed — stopping pipeline.")
        summary["status"] = "FAILED at build"
        return summary
    log.info("Index built: %d rows", build_result["rows"])

    # Step 4: Embed
    if not skip_embed:
        log.info("\n════ STEP 4: GENERATE EMBEDDINGS ════")
        embed_result = step_embed()
        summary["steps"]["embed"] = embed_result
        log.info("Embeddings done: %d new vectors", embed_result.get("embedded", 0))
    else:
        log.info("STEP 4: EMBEDDINGS — skipped")
        summary["steps"]["embed"] = {"skipped": True}

    # Step 5: Cache
    if not skip_cache:
        log.info("\n════ STEP 5: BUILD CACHE ════")
        cache_result = step_cache()
        summary["steps"]["cache"] = cache_result
        log.info("Cache built: %d entries", cache_result.get("entries", 0))
    else:
        log.info("STEP 5: CACHE — skipped")
        summary["steps"]["cache"] = {"skipped": True}

    # Final summary
    elapsed_total = round(time.time() - run_start.timestamp(), 1)
    summary["elapsed_total_s"] = elapsed_total
    summary["status"] = "OK"

    # Save run summary
    summary_path = settings.LOG_DIR / "last_pipeline_run.json"
    summary_path.write_text(json.dumps(summary, indent=2))

    log.info("\n════════════════════════════════════════════════════")
    log.info("  Pipeline complete in %.1fs", elapsed_total)
    log.info("  Index rows:  %d", build_result.get("rows", 0))
    log.info("  Cache entries: %d", summary["steps"].get("cache", {}).get("entries", 0))
    log.info("  Summary: %s", summary_path)
    log.info("════════════════════════════════════════════════════")

    return summary


# ── CLI ───────────────────────────────────────────────────────────────────────

def _parse_args():
    p = argparse.ArgumentParser(description="PRANA-G Data Curator Pipeline")
    p.add_argument("--skip-ingest", action="store_true",
                   help="Skip ingestion (use existing raw/ files)")
    p.add_argument("--skip-embed",  action="store_true",
                   help="Skip ChromaDB embedding generation")
    p.add_argument("--skip-cache",  action="store_true",
                   help="Skip surrogate cache build")
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    result = run(
        skip_ingest = args.skip_ingest,
        skip_embed  = args.skip_embed,
        skip_cache  = args.skip_cache,
    )
    print(f"\nPipeline status: {result['status']}")
    print(f"Total time: {result.get('elapsed_total_s', '?')}s")
