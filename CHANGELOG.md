# PRANA-G Data Curator — CHANGELOG

All notable changes to this project are documented here.
Format: [version] — date — description

---

## [3.0.0] — 2026-05-07

### Architecture — Complete Rewrite (Clean Package Structure)

**New folder layout:**
```
prana_g/
├── config/         settings, constants, API keys
├── ingestion/      one module per data source
├── pipeline/       merge → build → embed → cache
├── search/         hybrid search engine + location API
├── quality/        validator + cleaner
├── api/            FastAPI REST server
├── tests/          full pytest suite
├── data/           raw/ processed/ index/
└── logs/
```

**New / rewritten files:**
- `config/settings.py`              — centralised settings, all paths from here
- `ingestion/_base.py`              — shared make_row, rows_to_df, HTTP session
- `ingestion/nist_ingestion.py`     — all 118 elements + NIST WebBook thermo
- `ingestion/nasa_power_ingestion.py` — 50 India locations, real NASA POWER API
- `ingestion/uniprot_ingestion.py`  — Link-pagination, 7 organism queries
- `ingestion/pubchem_ingestion.py`  — CID-range batch with Lipinski filter
- `ingestion/chembl_ingestion.py`   — clinical-stage small molecules only
- `ingestion/materials_ingestion.py`— mp-api stable materials
- `ingestion/pdb_ingestion.py`      — RCSB REST search + entry fetch
- `ingestion/ncbi_gene_ingestion.py`— Entrez esearch/esummary, 10 organisms
- `ingestion/agristack_ingestion.py`— data.gov.in + synthetic fallback
- `ingestion/bhuvan_ingestion.py`   — Bhuvan WFS + SoilGrids fallback
- `ingestion/soilgrids_ingestion.py`— 0.5° India grid, 8 soil properties
- `pipeline/merge_all.py`           — schema validation + dedup on merge
- `pipeline/build_index.py`         — quality_score, DuckDB registration
- `pipeline/generate_embeddings.py` — skip-already-embedded, progress tracking
- `pipeline/build_cache.py`         — per-domain caches, optional Redis push
- `pipeline/run_pipeline.py`        — CLI flags, JSON summary, step-level error handling
- `search/prana_g_search.py`        — hybrid vector+keyword+property search
- `search/location_api.py`          — get_location_context(lat, lon) <100ms
- `quality/validator.py`            — 8-check validation suite, JSON report
- `quality/cleaner.py`              — auto-fix CID names, missing domains, tags
- `api/server.py`                   — 10 FastAPI endpoints, background tasks
- `backfill_chroma_missing.py`      — skip already-embedded rows
- `surrogate_cache.py`              — CLI: --build --get --search --stats --export
- `rag_pipeline.py`                 — ArXiv + PubMed auto-ingest with entity extraction
- `rag_scheduler.py`                — --now (single run) or --daemon (daily 02:00 IST)
- `tests/test_all.py`               — 35+ pytest tests across all modules

### Pending work resolved from v2
- ✅ OQMD ingestion — `scripts/oqmd_pull.py`
- ✅ GenBank metadata ingestion — `scripts/ncbi_genbank_pull.py`
- ✅ ZINC20 sample ingestion — `scripts/zinc20_pull.py`
- ✅ IMD weather (Open-Meteo fallback) — `scripts/imd_weather_pull.py`
- ✅ PubChem CID_XXXX generic name fix — `quality/cleaner.py`
- ✅ Lint/escape sequence fixes — `quality/cleaner.py`
- ✅ GitHub Actions CI — `.github/workflows/ci.yml`

---

## [2.1.0] — 2026-05-04

- Added `config/` package (domains.py, india_states.py, quality.py, settings.py)
- Added `scripts/` subdomain folders (00_infrastructure → 99_operations)
- Added `tests/test_all_fetches.py`
- Added `DATA_CONTRACTS.md`, `GOVERNANCE.md`, `MONITORING_RUNBOOK.md`
- Added `pyproject.toml`, `requirements.txt`

---

## [2.0.0] — 2026-05-03

- First working universal index: 19,705,102 byte parquet
- ChromaDB collection with vectors
- Surrogate cache built (cache.parquet 12.5 MB)
- AgriStack crops: 9,755,147 byte parquet
- Physics domain expanded

---

## [1.0.0] — 2026-04-30

- Initial repo setup
- Basic ingestion scripts (flat scripts/ folder)
- Raw parquet files for: aflow, chembl, genes, materials, pdb, proteins, pubchem, soilgrids
- First universal_index.parquet (4 MB)
- validation_report.json
