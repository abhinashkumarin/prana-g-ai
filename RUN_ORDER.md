# PRANA-G Data Curator — RUN ORDER

**Exact sequence to go from zero → working universal index → API server**

---

## Step 0 — Setup (run once)

```bash
# 1. Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows PowerShell
# source .venv/bin/activate     # Linux / Mac / WSL

# 2. Install all dependencies
pip install -r requirements.txt

# 3. Copy and fill API keys
copy .env.example .env          # Windows
# cp .env.example .env          # Linux

# Edit .env and add:
#   MP_API_KEY=...
#   NCBI_API_KEY=...
#   NCBI_EMAIL=...
#   DATA_GOV_IN_API_KEY=...     (optional)
#   BHUVAN_TOKEN=...            (optional)
```

---

## Step 1 — Run full pipeline (first time)

```bash
# Full run: ingest all sources + merge + index + embed + cache
python -m pipeline.run_pipeline

# Or skip ingestion if raw/ files already exist:
python -m pipeline.run_pipeline --skip-ingest

# Or skip both ingestion and re-embedding:
python -m pipeline.run_pipeline --skip-ingest --skip-embed
```

**What this runs in order:**

1. All ingestion modules → `data/raw/*.parquet`
2. `pipeline/merge_all.py` → `data/processed/universal_merged.parquet`
3. `pipeline/build_index.py` → `data/index/universal_index_final.parquet` + `prana_g.duckdb`
4. `pipeline/generate_embeddings.py` → `data/index/chroma_db/`
5. `pipeline/build_cache.py` → `data/index/cache.parquet`

---

## Step 2 — Validate the index

```bash
python -m quality.validator
# Report saved → data/index/validation_report.json
```

---

## Step 3 — Fix quality issues (if any)

```bash
python -m quality.cleaner
# Fixes CID names, empty descriptions, invalid domains, duplicate tags
```

---

## Step 4 — Start the API server

```bash
	python -m api.server
# OR:
uvicorn api.server:app --host 0.0.0.0 --port 8000

# API docs: http://localhost:8000/docs
# Health:   http://localhost:8000/
# Stats:    http://localhost:8000/stats
```

---

## Step 5 — Test everything works

```bash
pytest tests/test_all.py -v
```

---

## Step 6 — Daily auto-update (RAG pipeline)

```bash
# Run once manually:
python rag_scheduler.py --now

# Start daily daemon (keeps running, fires at 02:00 IST):
python rag_scheduler.py --daemon

# Windows Task Scheduler alternative:
#   Program:  C:\path\to\.venv\Scripts\python.exe
#   Args:     rag_scheduler.py --now
#   Trigger:  Daily at 02:00
```

---

## Individual module run commands

```bash
# Specific ingestion sources:
python -m ingestion.nist_ingestion
python -m ingestion.nasa_power_ingestion
python -m ingestion.uniprot_ingestion
python -m ingestion.pubchem_ingestion
python -m ingestion.chembl_ingestion
python -m ingestion.materials_ingestion
python -m ingestion.pdb_ingestion
python -m ingestion.ncbi_gene_ingestion
python -m ingestion.agristack_ingestion
python -m ingestion.bhuvan_ingestion
python -m ingestion.soilgrids_ingestion

# Pipeline steps individually:
python -m pipeline.merge_all
python -m pipeline.build_index
python -m pipeline.generate_embeddings
python -m pipeline.build_cache

# Backfill embeddings only for new rows:
python backfill_chroma_missing.py

# Surrogate cache CLI:
python surrogate_cache.py --build
python surrogate_cache.py --stats
python surrogate_cache.py --get mp_mp-2657
python surrogate_cache.py --search "titanium dioxide"
python surrogate_cache.py --export 500

# Location API test:
python search/location_api.py          # tests Jodhpur

# RAG pipeline (manual):
python rag_pipeline.py
```

---

## Expected output files after full run

| File                                         | Size (approx) |
| -------------------------------------------- | ------------- |
| `data/raw/*.parquet` (11 files)            | 500 MB total  |
| `data/processed/universal_merged.parquet`  | 800 MB        |
| `data/index/universal_index_final.parquet` | 500 MB        |
| `data/index/prana_g.duckdb`                | 400 MB        |
| `data/index/cache.parquet`                 | 50 MB         |
| `data/index/chroma_db/`                    | 2–4 GB       |
| `logs/`                                    | < 10 MB       |

---

## Target metrics

| Metric                   | Target   |
| ------------------------ | -------- |
| Total index rows         | 500,000+ |
| Cross-domain query time  | < 100 ms |
| Cache hit rate           | > 90%    |
| Embedding coverage       | 100%     |
| New entities/month (RAG) | 50,000+  |
| API response time        | < 200 ms |
