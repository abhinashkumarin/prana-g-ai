"""
tests/test_all.py
PRANA-G Data Curator — Full Test Suite

Covers:
  - config.settings
  - ingestion._base helpers
  - pipeline.merge_all (mocked parquet)
  - pipeline.build_index (mocked input)
  - quality.validator
  - quality.cleaner
  - search.prana_g_search (mocked index)
  - search.location_api
  - api.server (FastAPI TestClient)

Run:
    pytest tests/test_all.py -v
    pytest tests/test_all.py -v --tb=short -q
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

# Add repo root to path so imports work
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import settings


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

SAMPLE_ROWS = [
    {
        "entity_id":   "test_mat_001",
        "domain":      "materials",
        "name":        "TiO2",
        "description": "Titanium dioxide, wide bandgap semiconductor. Formation energy: -9.73 eV/atom.",
        "key_prop_1":  "-9.73",
        "key_prop_2":  "3.05",
        "key_prop_3":  "P42/mnm",
        "source":      "Materials Project",
        "source_id":   "mp-2657",
        "tags":        "materials,materials-project,semiconductor,tetragonal",
    },
    {
        "entity_id":   "test_chem_001",
        "domain":      "chemistry",
        "name":        "Aspirin",
        "description": "Aspirin (acetylsalicylic acid). MW 180.16 Da. LogP 1.19. Drug-like.",
        "key_prop_1":  "180.16",
        "key_prop_2":  "1.19",
        "key_prop_3":  "CC(=O)Oc1ccccc1C(=O)O",
        "source":      "PubChem",
        "source_id":   "2244",
        "tags":        "chemistry,pubchem,drug-like,small-molecule",
    },
    {
        "entity_id":   "test_bio_001",
        "domain":      "biology",
        "name":        "BRCA1",
        "description": "BRCA1 breast cancer gene in Homo sapiens. Chromosome 17.",
        "key_prop_1":  "BRCA1",
        "key_prop_2":  "Homo sapiens",
        "key_prop_3":  "17",
        "source":      "NCBI Gene",
        "source_id":   "672",
        "tags":        "biology,ncbi-gene,genomics,homo",
    },
    {
        "entity_id":   "test_env_001",
        "domain":      "environment",
        "name":        "Climate: Jodhpur, Rajasthan",
        "description": "NASA POWER climate data for Jodhpur. Annual temp 26.3°C. Precip 0.67 mm/day.",
        "key_prop_1":  "26.3",
        "key_prop_2":  "0.67",
        "key_prop_3":  "32.1",
        "source":      "NASA POWER",
        "source_id":   "Jodhpur_Rajasthan",
        "tags":        "environment,nasa-power,climate,india,rajasthan,hot-climate,arid",
    },
    {
        "entity_id":   "test_phys_001",
        "domain":      "physics",
        "name":        "Gold (Au)",
        "description": "Element Gold (Au), atomic number 79, atomic weight 196.967 u.",
        "key_prop_1":  "196.967",
        "key_prop_2":  "1337.3",
        "key_prop_3":  "3129.0",
        "source":      "NIST",
        "source_id":   "Au",
        "tags":        "physics,nist,element,periodic-table,period-6,group-11",
    },
]


@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame(SAMPLE_ROWS)


@pytest.fixture
def tmp_parquet(tmp_path, sample_df) -> Path:
    """Write sample_df to a temp parquet and return its path."""
    p = tmp_path / "test_index.parquet"
    sample_df.to_parquet(p, index=False)
    return p


# ─────────────────────────────────────────────────────────────────────────────
# config.settings
# ─────────────────────────────────────────────────────────────────────────────

class TestSettings:
    def test_schema_cols_count(self):
        assert len(settings.SCHEMA_COLS) == 10

    def test_required_cols_present(self):
        for col in ["entity_id", "domain", "name", "description", "source"]:
            assert col in settings.SCHEMA_COLS

    def test_domains_list(self):
        assert "materials" in settings.DOMAINS
        assert "biology"   in settings.DOMAINS
        assert "chemistry" in settings.DOMAINS
        assert "physics"   in settings.DOMAINS
        assert "environment" in settings.DOMAINS

    def test_dirs_created(self):
        assert settings.RAW_DIR.exists()
        assert settings.INDEX_DIR.exists()
        assert settings.LOG_DIR.exists()


# ─────────────────────────────────────────────────────────────────────────────
# ingestion._base helpers
# ─────────────────────────────────────────────────────────────────────────────

class TestIngestionBase:
    def test_make_row_all_fields(self):
        from ingestion._base import make_row
        row = make_row(
            entity_id   = "test_001",
            domain      = "chemistry",
            name        = "Water",
            description = "H2O",
            key_prop_1  = "18.015",
            key_prop_2  = "373.15",
            key_prop_3  = "273.15",
            source      = "NIST",
            source_id   = "H2O",
            tags        = "chemistry,nist",
        )
        assert row["entity_id"] == "test_001"
        assert row["domain"]    == "chemistry"
        assert row["name"]      == "Water"
        assert len(row) == 10

    def test_make_row_truncates_name(self):
        from ingestion._base import make_row
        long_name = "X" * 600
        row = make_row("id", "physics", long_name, "desc")
        assert len(row["name"]) <= 500

    def test_make_row_truncates_description(self):
        from ingestion._base import make_row
        long_desc = "Y" * 3000
        row = make_row("id", "physics", "name", long_desc)
        assert len(row["description"]) <= 2000

    def test_rows_to_df_schema(self):
        from ingestion._base import make_row, rows_to_df
        rows = [make_row(f"id_{i}", "biology", f"Gene{i}", f"desc {i}") for i in range(5)]
        df = rows_to_df(rows)
        assert list(df.columns) == settings.SCHEMA_COLS
        assert len(df) == 5

    def test_rows_to_df_dedup(self):
        from ingestion._base import make_row, rows_to_df
        rows = [make_row("dup_id", "biology", "Gene1", "desc")] * 3
        df = rows_to_df(rows)
        assert len(df) == 1

    def test_rows_to_df_empty(self):
        from ingestion._base import rows_to_df
        df = rows_to_df([])
        assert df.empty
        assert list(df.columns) == settings.SCHEMA_COLS


# ─────────────────────────────────────────────────────────────────────────────
# pipeline.merge_all
# ─────────────────────────────────────────────────────────────────────────────

class TestMergeAll:
    def test_merge_single_file(self, tmp_path, sample_df):
        from pipeline.merge_all import merge
        raw_dir = tmp_path / "raw"
        raw_dir.mkdir()
        sample_df.to_parquet(raw_dir / "sample.parquet", index=False)

        out = tmp_path / "merged.parquet"
        df  = merge(raw_dir=raw_dir, out_path=out)

        assert len(df) == len(sample_df)
        assert out.exists()

    def test_merge_deduplicates(self, tmp_path, sample_df):
        from pipeline.merge_all import merge
        raw_dir = tmp_path / "raw"
        raw_dir.mkdir()
        sample_df.to_parquet(raw_dir / "file1.parquet", index=False)
        sample_df.to_parquet(raw_dir / "file2.parquet", index=False)  # exact duplicate

        out = tmp_path / "merged.parquet"
        df  = merge(raw_dir=raw_dir, out_path=out)
        assert len(df) == len(sample_df)    # should deduplicate

    def test_merge_adds_missing_cols(self, tmp_path):
        from pipeline.merge_all import merge
        raw_dir = tmp_path / "raw"
        raw_dir.mkdir()
        partial = pd.DataFrame([{"entity_id": "x", "name": "X", "domain": "physics"}])
        partial.to_parquet(raw_dir / "partial.parquet", index=False)

        out = tmp_path / "merged.parquet"
        df  = merge(raw_dir=raw_dir, out_path=out)
        for col in settings.SCHEMA_COLS:
            assert col in df.columns

    def test_merge_empty_dir(self, tmp_path):
        from pipeline.merge_all import merge
        raw_dir = tmp_path / "empty_raw"
        raw_dir.mkdir()
        out = tmp_path / "merged.parquet"
        df  = merge(raw_dir=raw_dir, out_path=out)
        assert df.empty


# ─────────────────────────────────────────────────────────────────────────────
# pipeline.build_index
# ─────────────────────────────────────────────────────────────────────────────

class TestBuildIndex:
    def test_build_creates_parquet(self, tmp_path, sample_df):
        from pipeline.build_index import build
        merged = tmp_path / "merged.parquet"
        final  = tmp_path / "final.parquet"
        sample_df.to_parquet(merged, index=False)

        df = build(merged_path=merged, final_path=final)
        assert final.exists()
        assert len(df) == len(sample_df)

    def test_build_adds_quality_score(self, tmp_path, sample_df):
        from pipeline.build_index import build
        merged = tmp_path / "merged.parquet"
        final  = tmp_path / "final.parquet"
        sample_df.to_parquet(merged, index=False)

        df = build(merged_path=merged, final_path=final)
        assert "quality_score" in df.columns
        assert (df["quality_score"] >= 0.0).all()
        assert (df["quality_score"] <= 1.0).all()

    def test_build_drops_short_descriptions(self, tmp_path, sample_df):
        from pipeline.build_index import build
        bad_row = {
            "entity_id": "bad_001", "domain": "physics", "name": "X",
            "description": "hi",   # too short
            "key_prop_1": "", "key_prop_2": "", "key_prop_3": "",
            "source": "test", "source_id": "1", "tags": "",
        }
        df_with_bad = pd.concat([sample_df, pd.DataFrame([bad_row])], ignore_index=True)
        merged = tmp_path / "merged.parquet"
        final  = tmp_path / "final.parquet"
        df_with_bad.to_parquet(merged, index=False)

        df = build(merged_path=merged, final_path=final)
        assert "bad_001" not in df["entity_id"].values


# ─────────────────────────────────────────────────────────────────────────────
# quality.validator
# ─────────────────────────────────────────────────────────────────────────────

class TestValidator:
    def test_validate_clean_data_passes(self, tmp_path, sample_df):
        from quality.validator import validate
        index_path  = tmp_path / "index.parquet"
        report_path = tmp_path / "report.json"
        sample_df.to_parquet(index_path, index=False)

        report = validate(index_path=index_path, report_path=report_path)
        assert report["total_rows"] == len(sample_df)
        assert report_path.exists()

    def test_validate_detects_duplicates(self, tmp_path, sample_df):
        from quality.validator import validate
        df_dup = pd.concat([sample_df, sample_df.iloc[:2]], ignore_index=True)
        index_path  = tmp_path / "index.parquet"
        report_path = tmp_path / "report.json"
        df_dup.to_parquet(index_path, index=False)

        report = validate(index_path=index_path, report_path=report_path)
        assert report["checks"]["duplicates"]["duplicate_count"] > 0

    def test_validate_detects_generic_names(self, tmp_path, sample_df):
        from quality.validator import validate
        bad = sample_df.copy()
        bad.loc[0, "name"] = "CID_12345"
        index_path  = tmp_path / "index.parquet"
        report_path = tmp_path / "report.json"
        bad.to_parquet(index_path, index=False)

        report = validate(index_path=index_path, report_path=report_path)
        assert report["checks"]["generic_names"]["count"] > 0


# ─────────────────────────────────────────────────────────────────────────────
# quality.cleaner
# ─────────────────────────────────────────────────────────────────────────────

class TestCleaner:
    def test_clean_fixes_empty_description(self, tmp_path, sample_df):
        from quality.cleaner import clean
        df = sample_df.copy()
        df.loc[0, "description"] = ""
        index_path = tmp_path / "index.parquet"
        out_path   = tmp_path / "cleaned.parquet"
        df.to_parquet(index_path, index=False)

        cleaned = clean(index_path=index_path, output_path=out_path, fix_cids=False)
        assert cleaned.loc[cleaned["entity_id"] == df.loc[0, "entity_id"],
                            "description"].values[0] != ""

    def test_clean_normalises_tags(self, tmp_path, sample_df):
        from quality.cleaner import clean
        df = sample_df.copy()
        df.loc[0, "tags"] = "MATERIALS,Materials,materials,NIST"
        index_path = tmp_path / "index.parquet"
        out_path   = tmp_path / "cleaned.parquet"
        df.to_parquet(index_path, index=False)

        cleaned = clean(index_path=index_path, output_path=out_path, fix_cids=False)
        tags0 = cleaned.loc[cleaned["entity_id"] == df.loc[0, "entity_id"], "tags"].values[0]
        tag_list = tags0.split(",")
        assert len(tag_list) == len(set(tag_list))   # no duplicates

    def test_clean_fixes_missing_domain(self, tmp_path, sample_df):
        from quality.cleaner import clean
        df = sample_df.copy()
        df.loc[0, "domain"] = "invalid_domain"
        df.loc[0, "source"] = "PubChem"
        index_path = tmp_path / "index.parquet"
        out_path   = tmp_path / "cleaned.parquet"
        df.to_parquet(index_path, index=False)

        cleaned = clean(index_path=index_path, output_path=out_path, fix_cids=False)
        fixed_domain = cleaned.loc[
            cleaned["entity_id"] == df.loc[0, "entity_id"], "domain"
        ].values[0]
        assert fixed_domain in settings.DOMAINS


# ─────────────────────────────────────────────────────────────────────────────
# search.prana_g_search  (keyword + property; vector skipped without model)
# ─────────────────────────────────────────────────────────────────────────────

class TestPranaGSearch:
    @pytest.fixture
    def engine(self, tmp_parquet):
        from search.prana_g_search import PranaGSearch
        eng = PranaGSearch(index_path=tmp_parquet)
        eng._load_duckdb()
        return eng

    def test_keyword_search_returns_results(self, engine):
        results = engine.keyword_search("titanium", n_results=5)
        assert len(results) > 0
        assert results[0].domain == "materials"

    def test_keyword_search_domain_filter(self, engine):
        results = engine.keyword_search("gene", n_results=10, domain_filter="biology")
        for r in results:
            assert r.domain == "biology"

    def test_keyword_search_no_results(self, engine):
        results = engine.keyword_search("xyzzy_nonexistent_term_99999", n_results=5)
        assert results == []

    def test_property_search_band_gap(self, engine):
        results = engine.property_search(
            "band_gap", min_val=2.0, max_val=5.0, domain="materials"
        )
        assert isinstance(results, list)

    def test_property_search_mw(self, engine):
        results = engine.property_search(
            "molecular_weight", min_val=100.0, max_val=200.0, domain="chemistry"
        )
        assert len(results) >= 1
        assert results[0].domain == "chemistry"

    def test_stats(self, engine):
        s = engine.stats()
        assert "total_rows" in s
        assert s["total_rows"] == len(SAMPLE_ROWS)


# ─────────────────────────────────────────────────────────────────────────────
# search.location_api
# ─────────────────────────────────────────────────────────────────────────────

class TestLocationAPI:
    def test_nearest_city_jodhpur(self):
        from search.location_api import _nearest_city
        geo = _nearest_city(26.2389, 73.0243)
        assert geo["city"] == "Jodhpur"
        assert geo["state"] == "Rajasthan"
        assert geo["dist_km"] < 5.0

    def test_nearest_city_delhi(self):
        from search.location_api import _nearest_city
        geo = _nearest_city(28.6, 77.2)
        assert geo["city"] == "Delhi"

    def test_get_location_context_structure(self):
        from search.location_api import get_location_context
        ctx = get_location_context(26.2389, 73.0243, include_live_weather=False)
        assert "location" in ctx
        assert "soil"     in ctx
        assert "climate"  in ctx
        assert "agriculture" in ctx
        assert ctx["location"]["lat"]  == 26.2389
        assert ctx["location"]["lon"]  == 73.0243
        assert "_meta" in ctx

    def test_get_location_context_meta_elapsed(self):
        from search.location_api import get_location_context
        ctx = get_location_context(28.6139, 77.2090, include_live_weather=False)
        assert ctx["_meta"]["elapsed_ms"] >= 0


# ─────────────────────────────────────────────────────────────────────────────
# api.server  (FastAPI TestClient)
# ─────────────────────────────────────────────────────────────────────────────

class TestAPIServer:
    @pytest.fixture(autouse=True)
    def _patch_engine(self, tmp_parquet):
        """Patch the search engine to use a small test index."""
        from search.prana_g_search import PranaGSearch
        engine = PranaGSearch(index_path=tmp_parquet)

        import api.server as srv
        srv._search_engine = engine
        yield
        srv._search_engine = None

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from api.server import app
        return TestClient(app)

    def test_health(self, client):
        r = client.get("/")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_domains(self, client):
        r = client.get("/domains")
        assert r.status_code == 200
        assert "materials" in r.json()["domains"]

    def test_search_returns_results(self, client):
        r = client.post("/search", json={
            "query": "titanium", "n_results": 5, "mode": "keyword"
        })
        assert r.status_code == 200
        body = r.json()
        assert "results" in body
        assert body["count"] >= 0

    def test_search_invalid_mode(self, client):
        r = client.post("/search", json={
            "query": "test", "mode": "invalid_mode"
        })
        assert r.status_code == 422   # Pydantic validation error

    def test_location_endpoint(self, client):
        r = client.post("/location", json={
            "lat": 26.2389, "lon": 73.0243, "include_live_weather": False
        })
        assert r.status_code == 200
        body = r.json()
        assert "location" in body

    def test_location_out_of_bounds(self, client):
        r = client.post("/location", json={"lat": 90.0, "lon": 200.0})
        assert r.status_code == 422   # out of India bounds

    def test_entity_not_found(self, client):
        r = client.get("/entity/nonexistent_entity_id_xyz")
        assert r.status_code == 404


# ─────────────────────────────────────────────────────────────────────────────
# Run directly
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
