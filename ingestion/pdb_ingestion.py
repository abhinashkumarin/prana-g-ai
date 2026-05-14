"""
ingestion/pdb_ingestion.py
Fetches protein 3D structure metadata from RCSB PDB REST API.
Does NOT download .pdb files — metadata only (IDs, resolution, method, organism).

Output: data/raw/pdb_raw.parquet

Usage:
    from ingestion.pdb_ingestion import fetch
    df = fetch()
"""

import time
from typing import Optional

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib3.exceptions import NewConnectionError, MaxRetryError

from ingestion._base import get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
from config.settings import settings

log = get_logger("pdb")

SEARCH_URL  = "https://search.rcsb.org/rcsbsearch/v2/query"
DETAIL_URL  = "https://data.rcsb.org/rest/v1/core/entry/{pdb_id}"
PAGE_SIZE   = 250
TARGET      = settings.TARGETS.get("pdb", 10_000)

# ── Module-level flag: set True on DNS/connection failure ─────────────────────
# ── so remaining entries skip instantly without hanging ───────────────────────
_pdb_server_dead = False

# Search query: X-ray structures with resolution < 2.5 Å
SEARCH_BODY = {
    "query": {
        "type": "group",
        "logical_operator": "and",
        "nodes": [
            {
                "type": "terminal",
                "service": "text",
                "parameters": {
                    "attribute": "exptl.method",
                    "operator": "exact_match",
                    "value": "X-RAY DIFFRACTION",
                },
            },
            {
                "type": "terminal",
                "service": "text",
                "parameters": {
                    "attribute": "rcsb_entry_info.resolution_combined",
                    "operator": "less",
                    "value": 2.5,
                },
            },
        ],
    },
    "request_options": {
        "paginate": {"start": 0, "rows": PAGE_SIZE},
        "sort": [{"sort_by": "score", "direction": "desc"}],
    },
    "return_type": "entry",
}


def _make_pdb_detail_session() -> requests.Session:
    """
    Separate session for detail calls with lower retry count.
    Prevents hanging for minutes on a single dead entry.
    """
    s = requests.Session()
    adapter = HTTPAdapter(max_retries=Retry(
        total=1,                    # ← only 1 retry (was 3 in make_session)
        backoff_factor=1,
        status_forcelist=[500, 502, 503, 504],
        raise_on_status=False,
    ))
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    s.headers.update({"User-Agent": "PRANA-G DataCurator/1.0"})
    return s


def _search_pdb_ids(session: requests.Session, start: int, rows: int) -> list[str]:
    """Return PDB IDs from one search page."""
    body = {**SEARCH_BODY}
    body["request_options"] = {
        "paginate": {"start": start, "rows": rows},
        "sort": [{"sort_by": "score", "direction": "desc"}],
    }
    for attempt in range(settings.RETRY_MAX):
        try:
            r = session.post(SEARCH_URL, json=body, timeout=30)
            r.raise_for_status()
            data = r.json()
            return [hit["identifier"] for hit in data.get("result_set", [])]
        except Exception as exc:
            time.sleep(settings.RETRY_BACKOFF ** attempt)
            log.debug("PDB search page start=%d attempt %d: %s", start, attempt + 1, exc)
    return []


def _fetch_entry(pdb_id: str, session: requests.Session) -> Optional[dict]:
    """
    Fetch detailed metadata for one PDB entry.
    Catches ALL network errors including NameResolutionError / DNS failure
    so the pipeline never crashes on a single bad entry or network blip.
    """
    global _pdb_server_dead

    # ← If DNS/network already confirmed dead, skip instantly
    if _pdb_server_dead:
        return None

    url = DETAIL_URL.format(pdb_id=pdb_id)
    try:
        r = session.get(url, timeout=20)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    except (requests.exceptions.ConnectionError,
            requests.exceptions.Timeout,
            requests.exceptions.ConnectTimeout,
            requests.exceptions.ReadTimeout) as exc:
        err_str = str(exc)
        # DNS failure = network is gone — mark dead so rest of entries skip
        if "getaddrinfo failed" in err_str or "NameResolutionError" in err_str:
            _pdb_server_dead = True
            log.warning("  PDB DNS failure for %s — marking server dead, saving partial results", pdb_id)
        else:
            log.debug("  PDB fetch error for %s: %s", pdb_id, exc)
        return None

    except Exception as exc:
        # Catch-all: KeyboardInterrupt will NOT be caught here (it's BaseException)
        log.debug("  PDB unexpected error for %s: %s", pdb_id, exc)
        return None


def _parse_entry(pdb_id: str, data: dict) -> dict:
    """Convert PDB entry JSON to universal schema row."""
    # Basic info
    title    = data.get("struct", {}).get("title", "")
    method   = data.get("exptl", [{}])[0].get("method", "")
    res_list = data.get("rcsb_entry_info", {}).get("resolution_combined", [])
    res      = str(res_list[0]) if res_list else ""

    # Organism
    entity_src = data.get("rcsb_entity_source_organism", [{}])
    organism   = entity_src[0].get("ncbi_scientific_name", "") if entity_src else ""

    # Polymer info
    poly_info  = data.get("rcsb_entry_info", {})
    chain_count= str(poly_info.get("deposited_polymer_entity_instance_count", ""))
    atom_count = str(poly_info.get("deposited_atom_count", ""))

    # Release date
    release_dt = data.get("rcsb_accession_info", {}).get("initial_release_date", "")[:10]

    desc = (
        f"PDB structure {pdb_id}: {title}. "
        f"Method: {method}. Resolution: {res} Å. "
        f"Organism: {organism}. "
        f"Chains: {chain_count}. Total atoms: {atom_count}. "
        f"Released: {release_dt}."
    )

    tags = ["biology", "pdb", "protein-structure", method.lower().replace(" ", "-")]
    if organism:
        tags.append(organism.split()[0].lower())
    if res:
        try:
            if float(res) < 1.5:
                tags.append("high-resolution")
        except ValueError:
            pass

    return make_row(
        entity_id   = f"pdb_{pdb_id.lower()}",
        domain      = "biology",
        name        = f"PDB {pdb_id}: {title[:80]}",
        description = desc,
        key_prop_1  = res,
        key_prop_2  = organism,
        key_prop_3  = method,
        source      = "PDB",
        source_id   = pdb_id,
        tags        = ",".join(tags),
    )


def fetch() -> pd.DataFrame:
    """Fetch PDB protein structure metadata. Returns universal-schema DataFrame."""
    global _pdb_server_dead
    _pdb_server_dead = False    # reset at start of each fetch() call

    session        = make_session()
    detail_session = _make_pdb_detail_session()   # ← low-retry session for detail calls
    all_rows       = []
    seen: set[str] = set()
    start          = 0

    log.info("Fetching PDB — target %d structures", TARGET)

    while len(all_rows) < TARGET:
        # ← If network died mid-run, stop and save what we have
        if _pdb_server_dead:
            log.warning("  PDB network lost — saving %d partial rows", len(all_rows))
            break

        pdb_ids = _search_pdb_ids(session, start, PAGE_SIZE)
        if not pdb_ids:
            log.info("No more PDB IDs at start=%d", start)
            break

        for pdb_id in pdb_ids:
            if _pdb_server_dead:
                break
            if pdb_id in seen or len(all_rows) >= TARGET:
                continue
            seen.add(pdb_id)

            data = _fetch_entry(pdb_id, detail_session)
            polite_sleep(0.15)

            if data:
                all_rows.append(_parse_entry(pdb_id, data))

        log.info("  Processed %d structures (start=%d)", len(all_rows), start)
        start += PAGE_SIZE
        polite_sleep(0.5)

    df = rows_to_df(all_rows)
    path = save_raw(df, "pdb_raw")
    log.info("Saved %d PDB rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")