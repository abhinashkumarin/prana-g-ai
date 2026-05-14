"""
ingestion/_base.py
Shared helpers for all ingestion modules:
  - HTTP session with retry + backoff
  - Row normaliser to universal 10-field schema
  - Parquet save/load helpers
  - Logging setup
"""

import logging
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config.settings import settings

# ── Logging ───────────────────────────────────────────────────────────────────

def get_logger(name: str) -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-8s [%(name)s] %(message)s")
        )
        log.addHandler(handler)
        # File handler
        settings.LOG_DIR.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(settings.LOG_DIR / "ingestion.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s [%(name)s] %(message)s"))
        log.addHandler(fh)
    log.setLevel(logging.INFO)
    return log


# ── HTTP session with automatic retry ────────────────────────────────────────

def make_session(
    retries: int = settings.RETRY_MAX,
    backoff: float = settings.RETRY_BACKOFF,
    timeout: int   = settings.REQUEST_TIMEOUT,
) -> requests.Session:
    """Return a requests Session with retry / backoff pre-configured."""
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=backoff,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.request = lambda method, url, **kw: requests.Session.request(
        session, method, url, timeout=kw.pop("timeout", timeout), **kw
    )
    return session


# ── Universal schema normaliser ───────────────────────────────────────────────

EMPTY_ROW: dict[str, str] = {col: "" for col in settings.SCHEMA_COLS}


def make_row(
    entity_id  : str,
    domain     : str,
    name       : str,
    description: str,
    key_prop_1 : Any = "",
    key_prop_2 : Any = "",
    key_prop_3 : Any = "",
    source     : str = "",
    source_id  : str = "",
    tags       : str = "",
) -> dict[str, str]:
    """Return a dict matching the universal 10-field schema."""
    return {
        "entity_id"  : str(entity_id),
        "domain"     : str(domain),
        "name"       : str(name)[:500],
        "description": str(description)[:2000],
        "key_prop_1" : str(key_prop_1),
        "key_prop_2" : str(key_prop_2),
        "key_prop_3" : str(key_prop_3),
        "source"     : str(source),
        "source_id"  : str(source_id),
        "tags"       : str(tags),
    }


def rows_to_df(rows: list[dict]) -> pd.DataFrame:
    """Convert list of make_row dicts to a typed DataFrame."""
    if not rows:
        return pd.DataFrame(columns=settings.SCHEMA_COLS)
    df = pd.DataFrame(rows)[settings.SCHEMA_COLS]
    for col in settings.SCHEMA_COLS:
        df[col] = df[col].fillna("").astype(str)
    return df.drop_duplicates(subset=["entity_id"])


# ── Parquet I/O ───────────────────────────────────────────────────────────────

def save_raw(df: pd.DataFrame, name: str) -> Path:
    """Save a DataFrame to data/raw/<name>.parquet. Returns path."""
    path = settings.RAW_DIR / f"{name}.parquet"
    settings.RAW_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def load_raw(name: str) -> pd.DataFrame:
    """Load data/raw/<name>.parquet if it exists, else empty DataFrame."""
    path = settings.RAW_DIR / f"{name}.parquet"
    if not path.exists():
        return pd.DataFrame(columns=settings.SCHEMA_COLS)
    return pd.read_parquet(path)


# ── Rate-limit helper ─────────────────────────────────────────────────────────

def polite_sleep(seconds: float):
    time.sleep(seconds)
