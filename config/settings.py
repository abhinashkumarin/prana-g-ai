"""
config/settings.py
Central configuration for PRANA-G Data Curator.
All paths, API keys, domain constants, and tuning parameters live here.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ── Load .env ─────────────────────────────────────────────────────────────────
# Looks for .env in repo root (parent of config/)
_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT / ".env")


class Settings:
    # ── Repo layout ───────────────────────────────────────────────────────────
    ROOT_DIR        : Path = _ROOT
    DATA_DIR        : Path = _ROOT / "data"
    RAW_DIR         : Path = _ROOT / "data" / "raw"
    PROCESSED_DIR   : Path = _ROOT / "data" / "processed"
    INDEX_DIR       : Path = _ROOT / "data" / "index"
    LOG_DIR         : Path = _ROOT / "logs"

    # Key output files
    UNIVERSAL_INDEX : Path = INDEX_DIR  / "universal_index_final.parquet"
    CACHE_FILE      : Path = INDEX_DIR  / "cache.parquet"
    CHROMA_DIR      : Path = INDEX_DIR  / "chroma_db"
    DUCKDB_FILE     : Path = INDEX_DIR  / "prana_g.duckdb"

    # ── API Keys (from .env) ──────────────────────────────────────────────────
    MP_API_KEY          : str = os.getenv("MP_API_KEY", "")
    NCBI_API_KEY        : str = os.getenv("NCBI_API_KEY", "")
    NCBI_EMAIL          : str = os.getenv("NCBI_EMAIL", "pranag@example.com")
    DATA_GOV_IN_API_KEY : str = os.getenv("DATA_GOV_IN_API_KEY", "")
    BHUVAN_USERNAME     : str = os.getenv("BHUVAN_USERNAME", "")
    BHUVAN_PASSWORD     : str = os.getenv("BHUVAN_PASSWORD", "")
    BHUVAN_TOKEN        : str = os.getenv("BHUVAN_TOKEN", "")
    NASA_API_KEY        : str = os.getenv("NASA_API_KEY", "DEMO_KEY")

    # ── Embedding model ───────────────────────────────────────────────────────
    EMBED_MODEL         : str = "all-MiniLM-L6-v2"   # 384-dim, fast
    EMBED_BATCH_SIZE    : int = 256
    CHROMA_COLLECTION   : str = "prana_g_universal"

    # ── Universal schema fields (fixed order) ─────────────────────────────────
    SCHEMA_COLS : list[str] = [
        "entity_id", "domain", "name", "description",
        "key_prop_1", "key_prop_2", "key_prop_3",
        "source", "source_id", "tags",
    ]

    # ── Domain names ──────────────────────────────────────────────────────────
    DOMAINS : list[str] = [
        "biology", "materials", "chemistry", "physics", "environment",
    ]

    # ── Ingestion targets (rows per source) ───────────────────────────────────
    TARGETS : dict[str, int] = {
        "uniprot"           : 20_000,
        "pdb"               : 10_000,
        "ncbi_gene"         : 10_000,
        "materials_project" : 10_000,
        "aflow"             : 10_000,
        "oqmd"              : 50_000,
        "pubchem"           : 100_000,
        "chembl"            : 10_000,
        "zinc20"            : 100_000,
        "nist"              : 2_000,
        "nasa_power"        : 5_000,
        "agristack"         : 250_000,
        "bhuvan"            : 5_000,
        "soilgrids"         : 10_000,
        "imd"               : 500,
    }

    # ── HTTP defaults ─────────────────────────────────────────────────────────
    REQUEST_TIMEOUT : int   = 30      # seconds
    RETRY_MAX       : int   = 3
    RETRY_BACKOFF   : float = 1.5     # exponential base

    # ── Surrogate cache domains ───────────────────────────────────────────────
    CACHE_DOMAINS : list[str] = ["materials", "chemistry", "physics"]

    # ── FastAPI ───────────────────────────────────────────────────────────────
    API_HOST : str = "0.0.0.0"
    API_PORT : int = 8000
    API_RELOAD: bool = False

    def ensure_dirs(self):
        """Create all required directories if they don't exist."""
        for d in [self.RAW_DIR, self.PROCESSED_DIR, self.INDEX_DIR,
                  self.LOG_DIR, self.CHROMA_DIR]:
            d.mkdir(parents=True, exist_ok=True)

    def __repr__(self):
        return (
            f"Settings(root={self.ROOT_DIR}, "
            f"index={self.UNIVERSAL_INDEX.name}, "
            f"chroma={self.CHROMA_DIR.name})"
        )


settings = Settings()
settings.ensure_dirs()
