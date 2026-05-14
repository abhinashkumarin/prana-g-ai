"""
api/server.py
PRANA-G Data Curator — FastAPI REST Server

Endpoints:
  GET  /                        health check
  GET  /stats                   index stats
  POST /search                  hybrid cross-domain search
  POST /search/cross-domain     search all domains simultaneously
  POST /search/property         numeric property range search
  GET  /entity/{entity_id}      fetch one entity by ID
  POST /location                get_location_context(lat, lon)
  GET  /domains                 list all domains
  GET  /sources                 list all sources with counts
  POST /validate                trigger validation run
  POST /pipeline/build          trigger pipeline rebuild (admin)

Start server:
    python -m api.server
    uvicorn api.server:app --host 0.0.0.0 --port 8000 --reload
"""

import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from config.settings import settings

log = logging.getLogger("api.server")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

# ── App init ──────────────────────────────────────────────────────────────────
app = FastAPI(
    title       = "PRANA-G Data Curator API",
    description = "Universal cross-domain scientific data index for PRANA-G AI",
    version     = "3.0.0",
    docs_url    = "/docs",
    redoc_url   = "/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins     = ["*"],
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)

# Lazy-load search engine (avoid startup delay)
_search_engine = None

def get_engine():
    global _search_engine
    if _search_engine is None:
        from search.prana_g_search import PranaGSearch
        _search_engine = PranaGSearch()
    return _search_engine


# ── Pydantic models ───────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query         : str   = Field(..., example="molecule that conducts electricity and self-heals")
    n_results     : int   = Field(10, ge=1, le=100)
    domain_filter : Optional[str] = Field(None, example="materials")
    mode          : str   = Field("hybrid", pattern="^(hybrid|vector|keyword)$")


class PropertySearchRequest(BaseModel):
    property_name : str            = Field(..., example="band_gap")
    min_val       : Optional[float] = Field(None, example=1.5)
    max_val       : Optional[float] = Field(None, example=3.0)
    domain        : Optional[str]  = Field(None, example="materials")
    n_results     : int            = Field(20, ge=1, le=200)


class CrossDomainRequest(BaseModel):
    query        : str = Field(..., example="high temperature stable material for semiconductors")
    n_per_domain : int = Field(3, ge=1, le=20)


class LocationRequest(BaseModel):
    lat                  : float = Field(..., ge=6.0, le=38.0, example=26.2389)
    lon                  : float = Field(..., ge=68.0, le=98.0, example=73.0243)
    include_live_weather : bool  = Field(True)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/", tags=["Health"])
def health():
    """Health check."""
    return {
        "status":  "ok",
        "service": "PRANA-G Data Curator API",
        "version": "3.0.0",
    }


@app.get("/stats", tags=["Info"])
def stats():
    """Return index statistics."""
    try:
        engine = get_engine()
        return engine.stats()
    except Exception as exc:
        log.warning("Stats failed: %s", exc)
        return {"error": str(exc), "note": "Run pipeline first to build the index."}


@app.get("/domains", tags=["Info"])
def list_domains():
    """List all valid domains."""
    return {"domains": settings.DOMAINS}


@app.get("/sources", tags=["Info"])
def list_sources():
    """List all data sources with row counts."""
    try:
        import pandas as pd
        df = pd.read_parquet(settings.UNIVERSAL_INDEX, columns=["source", "domain"])
        counts = (
            df.groupby(["source", "domain"])
              .size()
              .reset_index(name="count")
              .sort_values("count", ascending=False)
              .to_dict("records")
        )
        return {"sources": counts, "total_rows": len(df)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/search", tags=["Search"])
def search(req: SearchRequest):
    """
    Hybrid cross-domain search.
    Combines vector (semantic) and keyword search.
    """
    try:
        engine  = get_engine()
        results = engine.search(
            query         = req.query,
            n_results     = req.n_results,
            domain_filter = req.domain_filter,
            mode          = req.mode,
        )
        return {
            "query":   req.query,
            "mode":    req.mode,
            "count":   len(results),
            "results": [r.to_dict() for r in results],
        }
    except Exception as exc:
        log.error("Search failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/search/cross-domain", tags=["Search"])
def cross_domain_search(req: CrossDomainRequest):
    """
    Search all domains simultaneously.
    Returns top N results per domain.
    """
    try:
        engine     = get_engine()
        by_domain  = engine.cross_domain_search(req.query, req.n_per_domain)
        response   = {}
        total      = 0
        for domain, results in by_domain.items():
            response[domain] = [r.to_dict() for r in results]
            total += len(results)
        return {
            "query":       req.query,
            "total_count": total,
            "by_domain":   response,
        }
    except Exception as exc:
        log.error("Cross-domain search failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/search/property", tags=["Search"])
def property_search(req: PropertySearchRequest):
    """
    Numeric property range search.

    Examples:
      - band_gap 1.5–3.0 eV (materials)
      - molecular_weight 100–500 Da (chemistry)
      - ph 6.0–7.5 (environment/soil)
      - temperature > 35 (environment/climate)
    """
    try:
        engine  = get_engine()
        results = engine.property_search(
            property_name = req.property_name,
            min_val       = req.min_val,
            max_val       = req.max_val,
            domain        = req.domain,
            n_results     = req.n_results,
        )
        return {
            "property":  req.property_name,
            "min":       req.min_val,
            "max":       req.max_val,
            "count":     len(results),
            "results":   [r.to_dict() for r in results],
        }
    except Exception as exc:
        log.error("Property search failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/entity/{entity_id}", tags=["Entity"])
def get_entity(entity_id: str):
    """Fetch one entity by its entity_id."""
    try:
        import pandas as pd
        df = pd.read_parquet(settings.UNIVERSAL_INDEX)
        row = df[df["entity_id"] == entity_id]
        if row.empty:
            raise HTTPException(status_code=404, detail=f"Entity '{entity_id}' not found.")
        return row.iloc[0].to_dict()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/location", tags=["Location"])
def location_context(req: LocationRequest):
    """
    Return complete context for any India location.

    Returns: soil, climate, agriculture, live weather.
    Target response time: <100ms (live weather adds ~300ms).
    """
    try:
        from search.location_api import get_location_context
        ctx = get_location_context(req.lat, req.lon, req.include_live_weather)
        return ctx
    except Exception as exc:
        log.error("Location context failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/validate", tags=["Admin"])
def run_validation(background_tasks: BackgroundTasks):
    """Trigger a validation run in the background."""
    def _run():
        from quality.validator import validate
        report = validate()
        log.info("Background validation complete: %s", "PASS" if report["all_pass"] else "FAIL")

    background_tasks.add_task(_run)
    return {"status": "validation started in background", "report_path": str(settings.INDEX_DIR / "validation_report.json")}


@app.post("/pipeline/build", tags=["Admin"])
def trigger_pipeline(
    skip_ingest: bool = True,
    skip_embed:  bool = False,
    background_tasks: BackgroundTasks = None,
):
    """
    Trigger a pipeline rebuild in the background.
    By default skips ingestion (too slow for API trigger).
    """
    def _run():
        from pipeline.run_pipeline import run
        run(skip_ingest=skip_ingest, skip_embed=skip_embed)

    background_tasks.add_task(_run)
    return {
        "status":       "pipeline started in background",
        "skip_ingest":  skip_ingest,
        "skip_embed":   skip_embed,
        "log":          str(settings.LOG_DIR / "pipeline_run.log"),
    }


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.server:app",
        host   = settings.API_HOST,
        port   = settings.API_PORT,
        reload = settings.API_RELOAD,
        log_level = "info",
    )
