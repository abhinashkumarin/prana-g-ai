"""
ingestion/pubchem_ingestion.py
Fetches compound data from PubChem PUG REST API.
  - Drug-like small molecules by CID range
  - SMILES, molecular formula, weight, LogP, bioactivity summary

Output: data/raw/pubchem_raw.parquet

Usage:
    from ingestion.pubchem_ingestion import fetch
    df = fetch()
"""

import time
from typing import Optional

import pandas as pd          # ← MOVED HERE (was inside fetch() function before)
import requests

from ingestion._base import get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
from config.settings import settings

log = get_logger("pubchem")

BASE_URL  = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
TARGET    = settings.TARGETS.get("pubchem", 100_000)
BATCH     = 100       # CIDs per request
SLEEP_S   = 0.22      # stay under 5 req/s

PROPERTIES = (
    "MolecularFormula,IUPACName,MolecularWeight,"
    "XLogP,HBondDonorCount,HBondAcceptorCount,"
    "RotatableBondCount,TPSA,Complexity,CanonicalSMILES"
)

# CID ranges to sample (broad coverage across chemical space)
CID_RANGES: list[tuple[int, int]] = [
    (1,        5_000),     # classic drugs, amino acids
    (5_001,   15_000),     # common organics
    (15_001,  30_000),
    (30_001,  60_000),
    (60_001, 100_000),
    (100_001, 200_000),
    (200_001, 400_000),
    (400_001, 700_000),
    (700_001, 1_000_000),
    (2_000_001, 2_100_000),  # newer entries
]


def _fetch_batch(cids: list[int], session: requests.Session) -> list[dict]:
    """Fetch property data for a batch of CIDs."""
    cid_str = ",".join(map(str, cids))
    url = f"{BASE_URL}/compound/cid/{cid_str}/property/{PROPERTIES}/JSON"
    for attempt in range(settings.RETRY_MAX):
        try:
            r = session.get(url, timeout=settings.REQUEST_TIMEOUT)
            if r.status_code == 503:
                time.sleep(5)
                continue
            if r.status_code == 404:
                return []
            r.raise_for_status()
            return r.json().get("PropertyTable", {}).get("Properties", [])
        except Exception as exc:
            if attempt < settings.RETRY_MAX - 1:
                time.sleep(settings.RETRY_BACKOFF ** attempt)
            else:
                log.debug("Batch %s..%s failed: %s", cids[0], cids[-1], exc)
    return []


def _normalize(prop: dict) -> Optional[dict]:
    """Map PubChem property dict to universal schema row."""
    cid     = prop.get("CID")
    if not cid:
        return None

    formula = prop.get("MolecularFormula", "")
    name    = prop.get("IUPACName") or f"CID_{cid}"
    mw      = prop.get("MolecularWeight", "")
    logp    = prop.get("XLogP", "")
    smiles  = prop.get("CanonicalSMILES", "")
    hbd     = prop.get("HBondDonorCount", "")
    hba     = prop.get("HBondAcceptorCount", "")
    tpsa    = prop.get("TPSA", "")
    rb      = prop.get("RotatableBondCount", "")

    # Lipinski check
    lipinski = True
    try:
        if float(mw) > 500 or float(logp) > 5 or int(hba) > 10 or int(hbd) > 5:
            lipinski = False
    except (TypeError, ValueError):
        pass

    desc = (
        f"PubChem compound CID {cid}: {name}. "
        f"Formula: {formula}. MW: {mw} Da. LogP: {logp}. "
        f"H-bond donors: {hbd}, acceptors: {hba}. "
        f"TPSA: {tpsa} Å². Rotatable bonds: {rb}. "
        f"SMILES: {str(smiles)[:100]}. "
        f"Lipinski rule-of-5: {'pass' if lipinski else 'fail'}."
    )

    tags = ["chemistry", "pubchem", "small-molecule"]
    if lipinski:
        tags.append("drug-like")
    if logp:
        try:
            tags.append("lipophilic" if float(logp) > 3 else "hydrophilic")
        except (TypeError, ValueError):
            pass

    return make_row(
        entity_id   = f"pubchem_{cid}",
        domain      = "chemistry",
        name        = str(name)[:200],
        description = desc,
        key_prop_1  = str(mw),
        key_prop_2  = str(logp),
        key_prop_3  = str(smiles)[:120],
        source      = "PubChem",
        source_id   = str(cid),
        tags        = ",".join(tags),
    )


def fetch() -> pd.DataFrame:
    """Fetch PubChem compounds. Returns universal-schema DataFrame."""
    session = make_session()
    all_rows: list[dict] = []
    seen: set[str] = set()

    log.info("Fetching PubChem — target %d rows", TARGET)

    for start_cid, end_cid in CID_RANGES:
        if len(all_rows) >= TARGET:
            break

        cid = start_cid
        while cid <= end_cid and len(all_rows) < TARGET:
            batch_cids = list(range(cid, min(cid + BATCH, end_cid + 1)))
            props = _fetch_batch(batch_cids, session)

            for prop in props:
                row = _normalize(prop)
                if row and row["entity_id"] not in seen:
                    seen.add(row["entity_id"])
                    all_rows.append(row)

            cid += BATCH
            polite_sleep(SLEEP_S)

            if len(all_rows) % 5000 == 0 and all_rows:
                log.info("  Progress: %d rows", len(all_rows))

    df = rows_to_df(all_rows)
    path = save_raw(df, "pubchem_raw")
    log.info("Saved %d PubChem rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(5).to_string())
    print(f"\nTotal: {len(df)} rows")