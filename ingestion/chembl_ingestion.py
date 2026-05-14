"""
ingestion/chembl_ingestion.py
Fetches bioactive small molecules from ChEMBL REST API.
Includes: molecule name, SMILES, MW, LogP, bioactivity targets.

Output: data/raw/chembl_raw.parquet

Usage:
    from ingestion.chembl_ingestion import fetch
    df = fetch()
"""

import time
from typing import Optional

import requests

from ingestion._base import get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
from config.settings import settings

log = get_logger("chembl")

BASE_URL  = "https://www.ebi.ac.uk/chembl/api/data"
PAGE_SIZE = 1000
TARGET    = settings.TARGETS.get("chembl", 10_000)


def _fetch_page(session: requests.Session, offset: int) -> tuple[list[dict], Optional[str]]:
    """Fetch one page of ChEMBL molecules. Returns (records, next_url)."""
    params = {
        "format":              "json",
        "limit":               PAGE_SIZE,
        "offset":              offset,
        "molecule_type":       "Small molecule",
        "max_phase__gte":      1,           # at least in clinical trials
        "molecule_properties__mw_freebase__lte": 600,
    }
    url = f"{BASE_URL}/molecule.json"
    for attempt in range(settings.RETRY_MAX):
        try:
            r = session.get(url, params=params, timeout=settings.REQUEST_TIMEOUT)
            r.raise_for_status()
            data  = r.json()
            mols  = data.get("molecules", [])
            nxt   = data.get("page_meta", {}).get("next")
            return mols, nxt
        except Exception as exc:
            wait = settings.RETRY_BACKOFF ** attempt
            log.warning("ChEMBL page offset=%d attempt %d failed: %s — retry in %.1fs",
                        offset, attempt + 1, exc, wait)
            time.sleep(wait)
    return [], None


def _parse_molecule(mol: dict) -> Optional[dict]:
    """Convert ChEMBL molecule JSON to universal schema row."""
    cid     = mol.get("molecule_chembl_id", "")
    name    = mol.get("pref_name") or cid
    props   = mol.get("molecule_properties") or {}
    struct  = mol.get("molecule_structures") or {}

    smiles  = struct.get("canonical_smiles", "")
    mw      = props.get("mw_freebase", "")
    logp    = props.get("alogp", "")
    hbd     = props.get("hbd", "")
    hba     = props.get("hba", "")
    tpsa    = props.get("psa", "")
    phase   = mol.get("max_phase", "")
    mtype   = mol.get("molecule_type", "")

    # Synonyms
    syns    = mol.get("molecule_synonyms", [])
    syn_str = ", ".join(s.get("molecule_synonym", "") for s in syns[:4] if s.get("molecule_synonym"))

    desc = (
        f"ChEMBL molecule {cid}: {name}. "
        f"Type: {mtype}. Max clinical phase: {phase}. "
        f"MW: {mw} Da. LogP: {logp}. "
        f"H-bond donors: {hbd}, acceptors: {hba}. TPSA: {tpsa} Å². "
        f"SMILES: {str(smiles)[:100]}. "
        f"Synonyms: {syn_str}."
    )

    tags = ["chemistry", "chembl", "bioactive", "small-molecule"]
    if phase:
        try:
            p = int(float(str(phase)))
            if p >= 4:
                tags.append("approved-drug")
            elif p >= 3:
                tags.append("phase-3")
            elif p >= 1:
                tags.append("clinical-candidate")
        except (ValueError, TypeError):
            pass

    return make_row(
        entity_id   = f"chembl_{cid.lower()}",
        domain      = "chemistry",
        name        = str(name)[:200],
        description = desc,
        key_prop_1  = str(mw),
        key_prop_2  = str(logp),
        key_prop_3  = str(smiles)[:120],
        source      = "ChEMBL",
        source_id   = cid,
        tags        = ",".join(tags),
    )


def fetch():
    """Fetch ChEMBL molecules. Returns universal-schema DataFrame."""
    session  = make_session()
    all_rows = []
    seen: set[str] = set()
    offset   = 0

    log.info("Fetching ChEMBL — target %d rows", TARGET)

    while len(all_rows) < TARGET:
        mols, nxt = _fetch_page(session, offset)
        if not mols:
            log.info("No more ChEMBL data at offset %d", offset)
            break

        for mol in mols:
            row = _parse_molecule(mol)
            if row and row["entity_id"] not in seen:
                seen.add(row["entity_id"])
                all_rows.append(row)

        log.info("  offset=%d  cumulative=%d", offset, len(all_rows))
        offset += PAGE_SIZE
        polite_sleep(0.3)

        if not nxt:
            break

    df = rows_to_df(all_rows)
    path = save_raw(df, "chembl_raw")
    log.info("Saved %d ChEMBL rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")
