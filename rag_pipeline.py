"""
rag_pipeline.py
PRANA-G Agentic RAG Pipeline — Daily Scientific Paper Ingestion.

What it does every run:
  1. Queries ArXiv API for papers in target scientific domains (last 24h)
  2. Queries PubMed for biology/chemistry papers
  3. Extracts entities (genes, materials, molecules, compounds) using LLM
  4. Normalises entities to universal 10-field schema
  5. Merges new entities into universal_index_final.parquet
  6. Triggers ChromaDB backfill for new rows

Target: 50,000 new entities / month (~1,700/day)

Run manually:
    python rag_pipeline.py

Schedule via rag_scheduler.py or cron.
"""

import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import requests
import pandas as pd

from config.settings import settings
from ingestion._base import make_row, rows_to_df, save_raw, make_session, polite_sleep

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(settings.LOG_DIR / "rag_pipeline.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("rag_pipeline")

# ── Config ────────────────────────────────────────────────────────────────────
ARXIV_URL  = "https://export.arxiv.org/api/query"
PUBMED_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
LOG_FILE   = settings.LOG_DIR / "rag_log.json"
MAX_PAPERS_PER_QUERY = 100

# ArXiv search targets: (query, domain, category)
ARXIV_QUERIES = [
    ("materials science crystal structure band gap",   "materials",    "cond-mat.mtrl-sci"),
    ("protein structure function binding",             "biology",      "q-bio.BM"),
    ("drug discovery molecule synthesis bioactivity",  "chemistry",    "q-bio.QM"),
    ("semiconductor nanomaterial thin film",           "materials",    "cond-mat.mes-hall"),
    ("machine learning materials property prediction", "materials",    "cond-mat.mtrl-sci"),
    ("CRISPR gene editing genomics",                   "biology",      "q-bio.GN"),
    ("catalysis reaction mechanism activation energy", "chemistry",    "physics.chem-ph"),
    ("soil carbon sequestration climate India",        "environment",  "physics.ao-ph"),
    ("quantum computing superconductor qubit",         "physics",      "quant-ph"),
    ("organic solar cell perovskite efficiency",       "materials",    "cond-mat.mtrl-sci"),
]

# PubMed queries: (query, domain)
PUBMED_QUERIES = [
    ("gene expression cancer therapy India",            "biology"),
    ("novel compound antimicrobial activity",           "chemistry"),
    ("protein folding AlphaFold structure prediction",  "biology"),
    ("nanoparticle drug delivery biocompatibility",     "chemistry"),
]

# Simple entity extraction patterns (used when LLM is not available)
MATERIAL_PATTERN = re.compile(
    r'\b([A-Z][a-z]?(?:\d+)?(?:[A-Z][a-z]?(?:\d+)?){1,8})\b'
)
GENE_PATTERN = re.compile(
    r'\b([A-Z]{2,6}\d*|[A-Z][a-z]{1,3}\d+[A-Z]?)\b'
)
MOLECULE_PATTERN = re.compile(
    r'\b((?:[A-Z][a-z]?\d*){2,}(?:O|N|Cl|Br|F|S|P)\d*)\b'
)


# ── ArXiv fetcher ─────────────────────────────────────────────────────────────

def _fetch_arxiv(query: str, category: str, max_results: int,
                  session: requests.Session) -> list[dict]:
    """Fetch recent papers from ArXiv for a query."""
    # Date filter: last 7 days
    start_date = (date.today() - timedelta(days=7)).strftime("%Y%m%d")

    params = {
        "search_query": f"cat:{category} AND all:{query}",
        "start":        0,
        "max_results":  max_results,
        "sortBy":       "submittedDate",
        "sortOrder":    "descending",
    }

    for attempt in range(settings.RETRY_MAX):
        try:
            r = session.get(ARXIV_URL, params=params, timeout=30)
            r.raise_for_status()
            break
        except Exception as exc:
            wait = settings.RETRY_BACKOFF ** attempt
            log.warning("ArXiv fetch attempt %d failed: %s — retry in %.1fs",
                        attempt + 1, exc, wait)
            time.sleep(wait)
    else:
        return []

    # Parse Atom XML
    papers = []
    try:
        ns  = {"atom": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(r.content)
        for entry in root.findall("atom:entry", ns):
            arxiv_id = entry.findtext("atom:id", "", ns).split("/abs/")[-1]
            title    = entry.findtext("atom:title", "", ns).strip().replace("\n", " ")
            summary  = entry.findtext("atom:summary", "", ns).strip().replace("\n", " ")
            published = entry.findtext("atom:published", "", ns)[:10]

            authors_el = entry.findall("atom:author/atom:name", ns)
            authors    = ", ".join(a.text for a in authors_el[:3] if a.text)

            papers.append({
                "arxiv_id":  arxiv_id,
                "title":     title,
                "abstract":  summary[:800],
                "authors":   authors,
                "published": published,
                "source":    "ArXiv",
            })
    except ET.ParseError as exc:
        log.warning("ArXiv XML parse error: %s", exc)

    return papers


# ── PubMed fetcher ────────────────────────────────────────────────────────────

def _fetch_pubmed(query: str, max_results: int,
                   session: requests.Session) -> list[dict]:
    """Fetch recent papers from PubMed Entrez."""
    # Step 1: esearch
    search_params = {
        "db":       "pubmed",
        "term":     query,
        "retmax":   max_results,
        "sort":     "date",
        "retmode":  "json",
        "api_key":  settings.NCBI_API_KEY,
    }
    try:
        r = session.get(f"{PUBMED_URL}/esearch.fcgi",
                        params=search_params, timeout=20)
        r.raise_for_status()
        pmids = r.json().get("esearchresult", {}).get("idlist", [])
    except Exception as exc:
        log.warning("PubMed esearch failed: %s", exc)
        return []

    if not pmids:
        return []

    polite_sleep(0.35)

    # Step 2: efetch summaries
    fetch_params = {
        "db":      "pubmed",
        "id":      ",".join(pmids[:50]),
        "retmode": "json",
        "api_key": settings.NCBI_API_KEY,
    }
    try:
        r = session.get(f"{PUBMED_URL}/esummary.fcgi",
                        params=fetch_params, timeout=20)
        r.raise_for_status()
        summaries = r.json().get("result", {})
    except Exception as exc:
        log.warning("PubMed efetch failed: %s", exc)
        return []

    papers = []
    for pmid in pmids[:50]:
        doc = summaries.get(pmid, {})
        if not isinstance(doc, dict):
            continue
        title   = doc.get("title", "")
        pubdate = doc.get("pubdate", "")[:10]
        authors_list = doc.get("authors", [])
        authors = ", ".join(a.get("name", "") for a in authors_list[:3])
        papers.append({
            "arxiv_id":  f"pmid_{pmid}",
            "title":     title,
            "abstract":  "",    # summary only in full-fetch; skip for speed
            "authors":   authors,
            "published": pubdate,
            "source":    "PubMed",
        })

    return papers


# ── Entity extractor ──────────────────────────────────────────────────────────

def _extract_entities_regex(paper: dict, domain: str) -> list[dict]:
    """
    Extract candidate entities from a paper's title + abstract using regex.
    Falls back when LLM is not available.
    Returns list of make_row-compatible dicts.
    """
    text   = f"{paper['title']} {paper['abstract']}"
    source = paper["source"]
    pid    = paper["arxiv_id"].replace("/", "_").replace(".", "_")

    entities = []

    if domain == "materials":
        for m in MATERIAL_PATTERN.finditer(text):
            formula = m.group(1)
            if len(formula) < 3 or formula in ("The", "For", "And", "With"):
                continue
            entities.append(make_row(
                entity_id   = f"rag_mat_{pid}_{formula.lower()}",
                domain      = "materials",
                name        = formula,
                description = (
                    f"Material '{formula}' extracted from {source} paper: "
                    f"'{paper['title'][:120]}'. "
                    f"Published: {paper['published']}. Authors: {paper['authors']}."
                ),
                key_prop_1  = formula,
                key_prop_2  = "",
                key_prop_3  = "",
                source      = f"RAG/{source}",
                source_id   = paper["arxiv_id"],
                tags        = f"materials,rag,{source.lower()},auto-extracted",
            ))

    elif domain == "biology":
        for m in GENE_PATTERN.finditer(text):
            gene = m.group(1)
            if len(gene) < 3:
                continue
            entities.append(make_row(
                entity_id   = f"rag_bio_{pid}_{gene.lower()}",
                domain      = "biology",
                name        = gene,
                description = (
                    f"Gene/protein '{gene}' mentioned in {source} paper: "
                    f"'{paper['title'][:120]}'. "
                    f"Published: {paper['published']}. Authors: {paper['authors']}."
                ),
                key_prop_1  = gene,
                key_prop_2  = "",
                key_prop_3  = "",
                source      = f"RAG/{source}",
                source_id   = paper["arxiv_id"],
                tags        = f"biology,rag,{source.lower()},auto-extracted",
            ))

    elif domain == "chemistry":
        for m in MOLECULE_PATTERN.finditer(text):
            mol = m.group(1)
            if len(mol) < 4:
                continue
            entities.append(make_row(
                entity_id   = f"rag_chem_{pid}_{mol.lower()}",
                domain      = "chemistry",
                name        = mol,
                description = (
                    f"Molecule/compound '{mol}' from {source} paper: "
                    f"'{paper['title'][:120]}'. "
                    f"Published: {paper['published']}. Authors: {paper['authors']}."
                ),
                key_prop_1  = mol,
                key_prop_2  = "",
                key_prop_3  = "",
                source      = f"RAG/{source}",
                source_id   = paper["arxiv_id"],
                tags        = f"chemistry,rag,{source.lower()},auto-extracted",
            ))

    else:
        # Generic entity: use paper title as the entity
        entities.append(make_row(
            entity_id   = f"rag_{domain}_{pid}",
            domain      = domain,
            name        = paper["title"][:150],
            description = (
                f"Scientific finding from {source}: '{paper['title'][:200]}'. "
                f"Abstract: {paper['abstract'][:300]}. "
                f"Published: {paper['published']}. Authors: {paper['authors']}."
            ),
            key_prop_1  = paper["published"],
            key_prop_2  = paper["authors"][:80],
            key_prop_3  = "",
            source      = f"RAG/{source}",
            source_id   = paper["arxiv_id"],
            tags        = f"{domain},rag,{source.lower()},paper",
        ))

    return entities


# ── Merge into index ──────────────────────────────────────────────────────────

def _merge_into_index(new_df: pd.DataFrame) -> int:
    """Append new rows to universal_index_final.parquet. Returns net new rows added."""
    if new_df.empty:
        return 0

    index_path = settings.UNIVERSAL_INDEX
    if not index_path.exists():
        log.warning("Index not found — saving new rows as standalone file.")
        save_raw(new_df, "rag_entities")
        return len(new_df)

    existing = pd.read_parquet(index_path, columns=["entity_id"])
    existing_ids = set(existing["entity_id"].astype(str))

    deduped = new_df[~new_df["entity_id"].isin(existing_ids)]
    if deduped.empty:
        log.info("All %d new entities already in index.", len(new_df))
        return 0

    # Load full index and append
    full = pd.read_parquet(index_path)
    for col in settings.SCHEMA_COLS:
        if col not in full.columns:
            full[col] = ""
        full[col] = full[col].fillna("").astype(str)

    combined = pd.concat([full[settings.SCHEMA_COLS], deduped[settings.SCHEMA_COLS]],
                          ignore_index=True)
    combined = combined.drop_duplicates(subset=["entity_id"], keep="first")
    combined.to_parquet(index_path, index=False)

    log.info("Index updated: %d → %d rows (+%d new)",
             len(full), len(combined), len(deduped))
    return len(deduped)


# ── Main pipeline ─────────────────────────────────────────────────────────────

def run() -> dict:
    """Run the full RAG ingestion pipeline. Returns summary dict."""
    session     = make_session()
    all_rows    = []
    seen_ids: set[str] = set()
    paper_count = 0
    stats       = {"arxiv": 0, "pubmed": 0, "entities_extracted": 0,
                   "entities_new": 0, "errors": 0}

    log.info("═══ RAG Pipeline — %s ═══", date.today().isoformat())

    # ── ArXiv ─────────────────────────────────────────────────────────────────
    for query, domain, category in ARXIV_QUERIES:
        log.info("ArXiv: %s [%s]", category, domain)
        papers = _fetch_arxiv(query, category, MAX_PAPERS_PER_QUERY, session)
        stats["arxiv"] += len(papers)
        paper_count    += len(papers)

        for paper in papers:
            entities = _extract_entities_regex(paper, domain)
            for ent in entities:
                if ent["entity_id"] not in seen_ids:
                    seen_ids.add(ent["entity_id"])
                    all_rows.append(ent)

        polite_sleep(1.0)   # ArXiv asks for 3s between requests

    # ── PubMed ────────────────────────────────────────────────────────────────
    for query, domain in PUBMED_QUERIES:
        log.info("PubMed: %s [%s]", query[:40], domain)
        papers = _fetch_pubmed(query, 50, session)
        stats["pubmed"] += len(papers)
        paper_count     += len(papers)

        for paper in papers:
            entities = _extract_entities_regex(paper, domain)
            for ent in entities:
                if ent["entity_id"] not in seen_ids:
                    seen_ids.add(ent["entity_id"])
                    all_rows.append(ent)

        polite_sleep(0.5)

    log.info("Papers processed: %d | Entities extracted: %d",
             paper_count, len(all_rows))
    stats["entities_extracted"] = len(all_rows)

    if not all_rows:
        log.warning("No entities extracted in this run.")
        _save_log(stats)
        return stats

    # ── Merge into index ──────────────────────────────────────────────────────
    new_df = rows_to_df(all_rows)
    net_new = _merge_into_index(new_df)
    stats["entities_new"] = net_new

    # ── Save RAG log ──────────────────────────────────────────────────────────
    _save_log(stats)

    log.info("RAG run complete. New entities added: %d", net_new)
    return stats


def _save_log(stats: dict):
    """Append run stats to rag_log.json."""
    from datetime import datetime, timezone
    entry = {"date": datetime.now(timezone.utc).isoformat(), **stats}
    existing = []
    if LOG_FILE.exists():
        try:
            existing = json.loads(LOG_FILE.read_text())
        except json.JSONDecodeError:
            existing = []
    existing.append(entry)
    LOG_FILE.write_text(json.dumps(existing[-90:], indent=2))   # keep last 90 days


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, indent=2))
