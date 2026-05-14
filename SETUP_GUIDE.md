# PRANA-G Data Curator — SETUP GUIDE
**Version 3.0.0 | Python 3.11+ | Windows / Linux / WSL**

---

## Prerequisites

| Tool | Version | Install |
|---|---|---|
| Python | 3.11+ | https://python.org |
| Git | any | https://git-scm.com |
| VS Code | any | https://code.visualstudio.com |
| 8 GB RAM | minimum | — |
| 20 GB disk | for data files | — |

---

## 1. Clone / Extract the project

```bash
# If using Git:
git clone https://github.com/yourname/prana_g.git
cd prana_g

# If using ZIP (downloaded from Claude):
# Extract prana_g.zip → prana_g/
cd prana_g
```

---

## 2. Create virtual environment

```bash
# Windows PowerShell
python -m venv .venv
.venv\Scripts\activate

# Linux / Mac / WSL
python3 -m venv .venv
source .venv/bin/activate
```

You should see `(.venv)` in your terminal prompt.

---

## 3. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

This installs ~15 packages including pandas, duckdb, chromadb, fastapi, sentence-transformers, etc.
First install takes 5–10 minutes (downloading PyTorch).

---

## 4. Set up API keys

```bash
# Windows
copy .env.example .env

# Linux / Mac
cp .env.example .env
```

Open `.env` in VS Code and fill in your keys:

```env
MP_API_KEY=your_materials_project_key       ← Required
NCBI_API_KEY=your_ncbi_key                  ← Strongly recommended
NCBI_EMAIL=your@email.com                   ← Required for NCBI
DATA_GOV_IN_API_KEY=your_datagov_key        ← Optional
BHUVAN_TOKEN=your_bhuvan_token              ← Optional
```

### Where to get free API keys:

| Key | URL | Time |
|---|---|---|
| Materials Project | https://materialsproject.org/api | Instant |
| NCBI | https://www.ncbi.nlm.nih.gov/account/ | Instant |
| data.gov.in | https://data.gov.in/user/register | Instant |
| Bhuvan/ISRO | https://bhuvan.nrsc.gov.in/ | 1–2 days |

> **Note:** If you skip optional keys, fallback data is used automatically.

---

## 5. Verify setup

```bash
python -c "import pandas, duckdb, chromadb, fastapi; print('All OK')"
```

---

## 6. Run the full pipeline

```bash
# Full run (fetches all data sources):
python -m pipeline.run_pipeline

# Quick run (skip fetching, use existing data/raw/ files):
python -m pipeline.run_pipeline --skip-ingest
```

Pipeline steps (automatic):
1. Fetch data from 11 sources → `data/raw/`
2. Merge → `data/processed/universal_merged.parquet`
3. Build index → `data/index/universal_index_final.parquet`
4. Generate embeddings → `data/index/chroma_db/`
5. Build cache → `data/index/cache.parquet`

---

## 7. Start the API server

```bash
python -m api.server
```

Open browser: **http://localhost:8000/docs**

---

## 8. Run tests

```bash
pytest tests/test_all.py -v
```

---

## VS Code Extensions (recommended)

- Python (Microsoft)
- Pylance
- Python Debugger
- REST Client (for API testing)
- SQLite Viewer (for DuckDB)

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` again |
| `MP_API_KEY not set` | Check `.env` file exists and has the key |
| ChromaDB error | Delete `data/index/chroma_db/` and re-run generate_embeddings |
| Slow embedding | Normal — first run downloads ~80MB model |
| Port 8000 busy | Change `API_PORT=8001` in `.env` |
