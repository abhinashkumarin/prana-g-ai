"""
ingestion/uniprot_ingestion.py
Fetches reviewed Swiss-Prot protein entries from UniProt REST API.
Follows Link-based pagination automatically.

Output: data/raw/uniprot_raw.parquet

Usage:
    from ingestion.uniprot_ingestion import fetch
    df = fetch()
"""

import re
from typing import Optional
import pandas as pd
import requests

from ingestion._base import get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
from config.settings import settings

log = get_logger("uniprot")

BASE_URL   = "https://rest.uniprot.org/uniprotkb/search"
PAGE_SIZE  = 500
TARGET     = settings.TARGETS.get("uniprot", 20_000)

# Fields to retrieve from UniProt
FIELDS = [
    "accession",
    "id",
    "protein_name",
    "gene_names",
    "organism_name",
    "length",
    "reviewed",
    "keyword"
]

# Query: reviewed (Swiss-Prot) entries from key organisms
QUERIES = [
    ("human proteins",       "(reviewed:true) AND (organism_id:9606)"),
    ("mouse proteins",       "(reviewed:true) AND (organism_id:10090)"),
    ("ecoli proteins",       "(reviewed:true) AND (organism_id:83333)"),
    ("arabidopsis proteins", "(reviewed:true) AND (organism_id:3702)"),
    ("rice proteins",        "(reviewed:true) AND (organism_id:39947)"),
    ("yeast proteins",       "(reviewed:true) AND (organism_id:559292)"),
    ("zebrafish proteins",   "(reviewed:true) AND (organism_id:7955)"),
]


def _parse_entry(entry: dict) -> dict:
    """Map a UniProt JSON entry to universal schema."""
    acc      = entry.get("primaryAccession", "")
    entry_id = entry.get("uniProtkbId", acc)
    seqlen   = entry.get("sequence", {}).get("length", "")

    # Protein name
    pnames   = entry.get("proteinDescription", {})
    rec      = pnames.get("recommendedName", {})
    full     = rec.get("fullName", {}).get("value", "") if rec else ""
    if not full:
        alt = pnames.get("alternativeNames", [])
        full = alt[0].get("fullName", {}).get("value", "") if alt else entry_id

    # Gene name
    genes    = entry.get("genes", [])
    gene     = genes[0].get("geneName", {}).get("value", "") if genes else ""

    # Organism
    organism = entry.get("organism", {}).get("scientificName", "")

    # Function comment
    comments = entry.get("comments", [])
    function = ""
    for c in comments:
        if c.get("commentType") == "FUNCTION":
            texts = c.get("texts", [])
            function = texts[0].get("value", "")[:300] if texts else ""
            break

    # GO biological process keywords
    keywords_list = entry.get("keywords", [])
    kw = ",".join(k.get("name", "") for k in keywords_list[:8] if k.get("name"))

    # PDB cross-refs
    xrefs   = entry.get("uniProtKBCrossReferences", [])
    pdb_ids = [x.get("id") for x in xrefs if x.get("database") == "PDB"][:3]
    pdb_str = ",".join(pdb_ids)

    description = (
        f"Protein {full} (UniProt {acc}) from {organism}. "
        f"Gene: {gene}. Sequence length: {seqlen} aa. "
        f"Function: {function} "
        f"PDB structures: {pdb_str}."
    ).strip()

    tags = ["biology", "uniprot", "protein", "swiss-prot"]
    if organism:
        tags.append(organism.split()[0].lower())
    if kw:
        tags += [k.strip().lower().replace(" ", "-") for k in kw.split(",") if k.strip()][:5]

    return make_row(
        entity_id   = f"uniprot_{acc}",
        domain      = "biology",
        name        = full or acc,
        description = description,
        key_prop_1  = gene,
        key_prop_2  = organism,
        key_prop_3  = str(seqlen),
        source      = "UniProt",
        source_id   = acc,
        tags        = ",".join(tags),
    )


def _fetch_query(label: str, query: str, session: requests.Session, max_rows: int) -> list[dict]:
    """Fetch all pages for one query, up to max_rows."""
    rows = []
    url  = BASE_URL
    params = {
    "query": query,
    "format": "json",
    "fields": ",".join(FIELDS),
    "size": 500,
}

    while url and len(rows) < max_rows:
        try:
            r = session.get(url, params=params, timeout=30)
            r.raise_for_status()
            data    = r.json()
            results = data.get("results", [])

            for entry in results:
                rows.append(_parse_entry(entry))

            # Follow Link header for next page
            link_header = r.headers.get("Link", "")
            match = re.search(r'<([^>]+)>;\s*rel="next"', link_header)
            url    = match.group(1) if match else None
            params = {}         # URL from Link header includes all params

            log.info("  %s: fetched %d rows (total %d)", label, len(results), len(rows))
            polite_sleep(0.3)

        except Exception as exc:
            log.warning("  %s: fetch error: %s", label, exc)
            break

    return rows[:max_rows]


def fetch() -> pd.DataFrame:
    """Fetch UniProt proteins. Returns universal-schema DataFrame."""
    session = make_session()
    all_rows: list[dict] = []
    seen: set[str] = set()
    per_query = max(1000, TARGET // len(QUERIES))

    log.info("Fetching UniProt — target %d rows, %d queries", TARGET, len(QUERIES))

    for label, query in QUERIES:
        if len(all_rows) >= TARGET:
            break
        rows = _fetch_query(label, query, session, per_query)
        for r in rows:
            if r["entity_id"] not in seen:
                seen.add(r["entity_id"])
                all_rows.append(r)

    df = rows_to_df(all_rows)
    path = save_raw(df, "uniprot_raw")
    log.info("Saved %d UniProt rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")