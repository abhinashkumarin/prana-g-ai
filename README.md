# PRANA-G Data Curator v3.0.0
**Universal Scientific Data Architecture — 500M+ Entity Index**

---

## What This Project Does

Builds a **universal data index** across 5 scientific domains — biology, materials, chemistry, physics, and environment — enabling PRANA-G AI to answer cross-domain questions like:

- *"Find me a material with band gap > 2 eV that's stable at 80°C"*
- *"What gene produces calcium carbonate at 45°C?"*
- *"What's the soil salinity in Jodhpur right now?"*
- *"Find a molecule that conducts electricity AND self-heals"*

---

## Quick Start

```bash
# 1. Setup
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env     # fill in API keys

# 2. Run pipeline
python -m pipeline.run_pipeline

# 3. Start API
python -m api.server
# Open: http://localhost:8000/docs

# 4. Test
pytest tests/test_all.py -v
```

See **SETUP_GUIDE.md** for detailed instructions.
See **RUN_ORDER.md** for all commands.

---

## Project Structure

```
prana_g/
├── config/                    ← Settings, API keys, constants
│   ├── __init__.py
│   └── settings.py
├── ingestion/                 ← One module per data source
│   ├── _base.py               ← Shared helpers (make_row, HTTP session)
│   ├── nist_ingestion.py      ← 118 elements + thermodynamics
│   ├── nasa_power_ingestion.py← India climate data (50 cities)
│   ├── uniprot_ingestion.py   ← 20,000 Swiss-Prot proteins
│   ├── pubchem_ingestion.py   ← 100,000 PubChem compounds
│   ├── chembl_ingestion.py    ← ChEMBL bioactive molecules
│   ├── materials_ingestion.py ← Materials Project crystals
│   ├── pdb_ingestion.py       ← PDB protein structures
│   ├── ncbi_gene_ingestion.py ← NCBI Gene records
│   ├── agristack_ingestion.py ← India crop data
│   ├── bhuvan_ingestion.py    ← ISRO soil data
│   └── soilgrids_ingestion.py ← SoilGrids India grid
├── pipeline/                  ← Data processing pipeline
│   ├── merge_all.py           ← Merge all raw → universal_merged.parquet
│   ├── build_index.py         ← Build final index + DuckDB
│   ├── generate_embeddings.py ← ChromaDB vector embeddings
│   ├── build_cache.py         ← Surrogate property cache
│   └── run_pipeline.py        ← Master orchestrator (run this)
├── search/                    ← Search engine
│   ├── prana_g_search.py      ← Hybrid vector + keyword + property search
│   └── location_api.py        ← get_location_context(lat, lon)
├── quality/                   ← Data quality
│   ├── validator.py           ← 8-check validation suite
│   └── cleaner.py             ← Auto-fix bad rows
├── api/                       ← REST API
│   └── server.py              ← FastAPI server (10 endpoints)
├── tests/
│   └── test_all.py            ← 35+ pytest tests
├── backfill_chroma_missing.py ← Embed new rows in ChromaDB
├── surrogate_cache.py         ← Cache CLI (--build --get --search)
├── rag_pipeline.py            ← Daily ArXiv + PubMed auto-ingest
├── rag_scheduler.py           ← Daily scheduler (--now or --daemon)
├── data/
│   ├── raw/                   ← Raw parquet files (auto-created)
│   ├── processed/             ← Merged parquet (auto-created)
│   └── index/                 ← Final index + ChromaDB (auto-created)
├── logs/                      ← Log files (auto-created)
├── requirements.txt
├── .env.example
├── SETUP_GUIDE.md
├── RUN_ORDER.md
└── CHANGELOG.md
```

---

## Data Sources

| Domain | Source | Target Rows |
|---|---|---|
| Biology | UniProt, PDB, NCBI Gene | 40,000 |
| Materials | Materials Project, NIST | 12,000 |
| Chemistry | PubChem, ChEMBL | 110,000 |
| Physics | NIST Elements + Thermo | 2,000 |
| Environment | NASA POWER, SoilGrids, Bhuvan, AgriStack | 270,000 |
| **TOTAL** | | **~435,000+** |

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Health check |
| GET | `/stats` | Index statistics |
| POST | `/search` | Hybrid search |
| POST | `/search/cross-domain` | All domains at once |
| POST | `/search/property` | Numeric range filter |
| GET | `/entity/{id}` | Fetch one entity |
| POST | `/location` | Location context (soil+weather+agri) |
| GET | `/domains` | List domains |
| GET | `/sources` | Source breakdown |
| POST | `/validate` | Trigger validation |

---

## Daily Auto-Update

```bash
# Run once:
python rag_scheduler.py --now

# Run as daemon (every day at 02:00 IST):
python rag_scheduler.py --daemon
```

Reads ArXiv + PubMed papers daily, extracts entities, adds to index automatically.
Target: **50,000 new entities / month.**
