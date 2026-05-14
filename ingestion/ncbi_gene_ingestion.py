"""
ingestion/ncbi_gene_ingestion.py
Fetches gene records from NCBI Gene database via Biopython Entrez.

Requires: pip install biopython
API key: set NCBI_API_KEY and NCBI_EMAIL in .env

Output: data/raw/ncbi_gene_raw.parquet

Usage:
    from ingestion.ncbi_gene_ingestion import fetch
    df = fetch()
"""

import os
import time
from typing import Optional

from ingestion._base import get_logger, make_row, rows_to_df, save_raw, polite_sleep
from config.settings import settings

log = get_logger("ncbi_gene")

TARGET     = settings.TARGETS.get("ncbi_gene", 10_000)
BATCH_SIZE = 200
SLEEP_S    = 0.35 if not settings.NCBI_API_KEY else 0.1

# Organisms to search: (label, NCBI taxon ID, max_results)
SEARCH_TARGETS = [
    ("human",       "9606",   3000),
    ("mouse",       "10090",  2000),
    ("rice",        "39947",  1000),
    ("arabidopsis", "3702",   1000),
    ("ecoli",       "83333",  1000),
    ("wheat",       "4565",    500),
    ("chickpea",    "3827",    500),
    ("cotton",      "3635",    500),
    ("sorghum",     "4558",    500),
    ("potato",      "4113",    500),
]


def _setup_entrez():
    """Configure Biopython Entrez with credentials."""
    try:
        from Bio import Entrez
        Entrez.email   = settings.NCBI_EMAIL
        Entrez.api_key = settings.NCBI_API_KEY
        return Entrez
    except ImportError:
        log.error("biopython not installed. Run: pip install biopython")
        return None


def _esearch(Entrez, taxon_id: str, max_results: int) -> list[str]:
    """Search NCBI Gene for a taxon, return list of gene UIDs."""
    query = f"{taxon_id}[Taxonomy ID] AND alive[property]"
    try:
        with Entrez.esearch(db="gene", term=query, retmax=max_results) as handle:
            record = Entrez.read(handle)
        return record.get("IdList", [])
    except Exception as exc:
        log.warning("esearch taxon=%s failed: %s", taxon_id, exc)
        return []


def _esummary_batch(Entrez, uid_list: list[str]) -> list[dict]:
    """Fetch gene summaries for a batch of UIDs."""
    ids_str = ",".join(uid_list)
    for attempt in range(settings.RETRY_MAX):
        try:
            with Entrez.esummary(db="gene", id=ids_str) as handle:
                data = Entrez.read(handle)
            result = data.get("DocumentSummarySet", {}).get("DocumentSummary", [])
            return list(result) if result else []
        except Exception as exc:
            wait = settings.RETRY_BACKOFF ** attempt
            log.debug("esummary attempt %d failed: %s — retry in %.1fs", attempt + 1, exc, wait)
            time.sleep(wait)
    return []


def _parse_gene(rec) -> Optional[dict]:
    """Convert Entrez DocumentSummary to universal schema row."""

    try:
        # Debug
        if not rec:
            return None

        # UID extraction
        uid = ""

        try:
            if hasattr(rec, "attributes"):
                uid = str(rec.attributes.get("uid", ""))
        except Exception:
            pass

        # Fallback UID
        if not uid:
            try:
                uid = str(rec.get("Id", ""))
            except Exception:
                pass

        if not uid:
            return None

        # Convert record safely
        try:
            rec_dict = dict(rec)
        except Exception:
            rec_dict = rec

        # Fields
        gene_name = str(
            rec_dict.get("Name", "")
        ).strip()

        description = str(
            rec_dict.get("Description", "")
        ).strip()

        chromosome = str(
            rec_dict.get("Chromosome", "")
        ).strip()

        maploc = str(
            rec_dict.get("MapLocation", "")
        ).strip()

        summary = str(
            rec_dict.get("Summary", "")
        ).strip()[:500]

        aliases = str(
            rec_dict.get("OtherAliases", "")
        ).strip()

        # Organism
        organism = ""

        try:
            org = rec_dict.get("Organism", {})

            if isinstance(org, dict):
                organism = str(
                    org.get("ScientificName", "")
                ).strip()
            else:
                organism = str(org).strip()

        except Exception:
            organism = ""

        # Build description
        full_desc = (
            f"Gene {gene_name} ({description}) "
            f"in {organism}. "
            f"Chromosome {chromosome}, "
            f"locus {maploc}. "
            f"Aliases: {aliases}. "
            f"{summary}"
        ).strip()

        # Tags
        tags = [
            "biology",
            "genomics",
            "ncbi-gene"
        ]

        if organism:
            tags.append(
                organism.split()[0].lower()
            )

        # Final row
        row = make_row(
            entity_id=f"ncbi_gene_{uid}",
            domain="biology",
            name=gene_name or f"Gene_{uid}",
            description=full_desc,
            key_prop_1=gene_name,
            key_prop_2=organism,
            key_prop_3=chromosome,
            source="NCBI Gene",
            source_id=uid,
            tags=",".join(tags),
        )

        return row

    except Exception as exc:
        log.debug(
            "parse_gene failed: %s",
            exc
        )
        return None


def fetch():
    """Fetch NCBI Gene records. Returns universal-schema DataFrame."""
    Entrez = _setup_entrez()
    if Entrez is None:
        return rows_to_df([])

    all_rows: list[dict] = []
    seen: set[str] = set()

    log.info("Fetching NCBI Gene — target %d rows", TARGET)

    for label, taxon_id, max_results in SEARCH_TARGETS:
        if len(all_rows) >= TARGET:
            break

        log.info("  Searching: %s (taxon %s, max %d)", label, taxon_id, max_results)
        uid_list = _esearch(Entrez, taxon_id, max_results)
        log.info("  Found %d UIDs for %s", len(uid_list), label)

        for i in range(0, len(uid_list), BATCH_SIZE):
            if len(all_rows) >= TARGET:
                break
            batch = uid_list[i : i + BATCH_SIZE]
            docs  = _esummary_batch(Entrez, batch)
            polite_sleep(SLEEP_S)

            for rec in docs:
                row = _parse_gene(rec)
                if row and row["entity_id"] not in seen:
                    seen.add(row["entity_id"])
                    all_rows.append(row)

        log.info("  %s done. Cumulative: %d rows", label, len(all_rows))

    df = rows_to_df(all_rows)
    path = save_raw(df, "ncbi_gene_raw")
    log.info("Saved %d NCBI Gene rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")