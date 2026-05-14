"""
search/prana_g_search.py
PRANA-G Hybrid Cross-Domain Search Engine.

Combines three search modes:
  1. Vector search   — semantic similarity via ChromaDB
  2. Keyword search  — DuckDB full-text filter on name/description/tags
  3. Property search — numeric range queries (band_gap, MW, temp, pH, etc.)

Returns a unified ranked result list across all domains.

Usage:
    from search.prana_g_search import PranaGSearch

    engine = PranaGSearch()

    # Semantic search
    results = engine.search("find a molecule that binds to protein at 37°C")

    # Property filter
    results = engine.property_search("band_gap", min_val=1.5, max_val=3.0, domain="materials")

    # Cross-domain
    results = engine.cross_domain_search("high temperature stable material")
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Any

import pandas as pd

from config.settings import settings

log = logging.getLogger("search.prana_g")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )


@dataclass
class SearchResult:
    entity_id  : str
    domain     : str
    name       : str
    description: str
    source     : str
    tags       : str
    key_prop_1 : str = ""
    key_prop_2 : str = ""
    key_prop_3 : str = ""
    score      : float = 0.0
    match_type : str = "unknown"   # "vector", "keyword", "property", "hybrid"

    def to_dict(self) -> dict:
        return {
            "entity_id":   self.entity_id,
            "domain":      self.domain,
            "name":        self.name,
            "description": self.description[:300],
            "source":      self.source,
            "tags":        self.tags,
            "key_prop_1":  self.key_prop_1,
            "key_prop_2":  self.key_prop_2,
            "key_prop_3":  self.key_prop_3,
            "score":       round(self.score, 4),
            "match_type":  self.match_type,
        }


class PranaGSearch:
    """
    PRANA-G Hybrid Search Engine.

    Initialises lazily — heavy models only loaded on first search call.
    """

    def __init__(
        self,
        index_path  : Optional[Path] = None,
        chroma_dir  : Optional[Path] = None,
        cache_path  : Optional[Path] = None,
    ):
        self.index_path  = index_path  or settings.UNIVERSAL_INDEX
        self.chroma_dir  = chroma_dir  or settings.CHROMA_DIR
        self.cache_path  = cache_path  or settings.CACHE_FILE

        self._df: Optional[pd.DataFrame]    = None
        self._collection                    = None
        self._embed_model                   = None
        self._con                           = None   # DuckDB connection

    # ── Lazy loaders ──────────────────────────────────────────────────────────

    def _load_index(self):
        if self._df is None:
            if not self.index_path.exists():
                raise FileNotFoundError(
                    f"Index not found: {self.index_path}\n"
                    "Run pipeline/run_pipeline.py first."
                )
            self._df = pd.read_parquet(self.index_path)
            log.info("Index loaded: %d rows", len(self._df))

    def _load_duckdb(self):
        if self._con is None:
            import duckdb
            self._load_index()
            self._con = duckdb.connect(":memory:")
            self._con.execute(
                f"CREATE TABLE idx AS SELECT * FROM read_parquet('{self.index_path}')"
            )
            log.info("DuckDB in-memory index ready (%d rows)", len(self._df))

    def _load_chroma(self):
        if self._collection is None:
            try:
                import chromadb
                from chromadb.config import Settings as ChromaSettings
                client = chromadb.PersistentClient(
                    path=str(self.chroma_dir),
                    settings=ChromaSettings(anonymized_telemetry=False),
                )
                self._collection = client.get_or_create_collection(
                    name=settings.CHROMA_COLLECTION,
                    metadata={"hnsw:space": "cosine"},
                )
                log.info("ChromaDB collection loaded: %d vectors",
                         self._collection.count())
            except Exception as exc:
                log.warning("ChromaDB not available: %s — vector search disabled.", exc)

    def _load_embed_model(self):
        if self._embed_model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._embed_model = SentenceTransformer(settings.EMBED_MODEL)
            except ImportError:
                log.warning("sentence-transformers not installed — vector search disabled.")

    # ── Core search methods ───────────────────────────────────────────────────

    def vector_search(
        self,
        query: str,
        n_results: int = 20,
        domain_filter: Optional[str] = None,
    ) -> list[SearchResult]:
        """Semantic vector search via ChromaDB."""
        self._load_embed_model()
        self._load_chroma()
        self._load_index()

        if self._embed_model is None or self._collection is None:
            return []

        try:
            query_vec = self._embed_model.encode(
                [query], normalize_embeddings=True
            ).tolist()

            where = {"domain": domain_filter} if domain_filter else None

            res = self._collection.query(
                query_embeddings = query_vec,
                n_results        = n_results * 2,   # overfetch for reranking
                where            = where,
                include          = ["distances", "metadatas", "documents"],
            )

            ids       = res.get("ids", [[]])[0]
            distances = res.get("distances", [[]])[0]

            # Fetch full rows from parquet index
            id_set    = set(ids)
            df_hits   = self._df[self._df["entity_id"].isin(id_set)].copy()
            dist_map  = dict(zip(ids, distances))

            results = []
            for _, row in df_hits.iterrows():
                dist  = dist_map.get(row["entity_id"], 1.0)
                score = max(0.0, 1.0 - dist)   # cosine distance → similarity
                results.append(SearchResult(
                    entity_id   = row["entity_id"],
                    domain      = row["domain"],
                    name        = row["name"],
                    description = row["description"],
                    source      = row["source"],
                    tags        = row["tags"],
                    key_prop_1  = row["key_prop_1"],
                    key_prop_2  = row["key_prop_2"],
                    key_prop_3  = row["key_prop_3"],
                    score       = score,
                    match_type  = "vector",
                ))

            results.sort(key=lambda r: r.score, reverse=True)
            return results[:n_results]

        except Exception as exc:
            log.warning("Vector search failed: %s", exc)
            return []

    def keyword_search(
        self,
        query: str,
        n_results: int = 20,
        domain_filter: Optional[str] = None,
    ) -> list[SearchResult]:
        """Full-text keyword search via DuckDB LIKE / ILIKE."""
        self._load_duckdb()

        # Build ILIKE conditions across text columns
        terms = [t.strip() for t in query.split() if len(t.strip()) >= 2]
        if not terms:
            return []

        conditions = []
        params: list[str] = []
        for term in terms[:8]:   # limit to 8 terms
            like_val = f"%{term}%"
            conditions.append(
                "(LOWER(name) LIKE LOWER(?) OR "
                " LOWER(description) LIKE LOWER(?) OR "
                " LOWER(tags) LIKE LOWER(?))"
            )
            params.extend([like_val, like_val, like_val])

        where_clause = " AND ".join(conditions)
        if domain_filter:
            where_clause += f" AND domain = '{domain_filter}'"

        sql = f"""
            SELECT entity_id, domain, name, description,
                   source, tags, key_prop_1, key_prop_2, key_prop_3
            FROM idx
            WHERE {where_clause}
            LIMIT {n_results * 3}
        """

        try:
            rows = self._con.execute(sql, params).fetchdf()
        except Exception as exc:
            log.warning("Keyword search failed: %s", exc)
            return []

        results = []
        for _, row in rows.iterrows():
            # Simple relevance: count how many terms appear in name vs description
            name_hits = sum(
                1 for t in terms if t.lower() in str(row["name"]).lower()
            )
            score = 0.3 + 0.07 * name_hits   # base + name bonus
            results.append(SearchResult(
                entity_id   = row["entity_id"],
                domain      = row["domain"],
                name        = row["name"],
                description = row["description"],
                source      = row["source"],
                tags        = row["tags"],
                key_prop_1  = row["key_prop_1"],
                key_prop_2  = row["key_prop_2"],
                key_prop_3  = row["key_prop_3"],
                score       = min(score, 1.0),
                match_type  = "keyword",
            ))

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:n_results]

    def property_search(
        self,
        property_name: str,
        min_val: Optional[float] = None,
        max_val: Optional[float] = None,
        domain: Optional[str]    = None,
        n_results: int           = 20,
    ) -> list[SearchResult]:
        """
        Numeric property range search.
        property_name maps to key_prop_1 for known properties:
          band_gap, formation_energy → key_prop_1 (materials)
          molecular_weight, mw       → key_prop_1 (chemistry)
          temperature, temp          → key_prop_1 (environment)
          ph, pH                     → key_prop_1 (environment/soil)
          melting_point              → key_prop_2 (physics)
        """
        self._load_duckdb()

        # Map property name to column and domain
        PROP_MAP = {
            "band_gap":          ("key_prop_1", "materials"),
            "formation_energy":  ("key_prop_1", "materials"),
            "molecular_weight":  ("key_prop_1", "chemistry"),
            "mw":                ("key_prop_1", "chemistry"),
            "logp":              ("key_prop_2", "chemistry"),
            "temperature":       ("key_prop_1", "environment"),
            "temp":              ("key_prop_1", "environment"),
            "ph":                ("key_prop_1", "environment"),
            "melting_point":     ("key_prop_2", "physics"),
            "boiling_point":     ("key_prop_3", "physics"),
        }

        col, default_domain = PROP_MAP.get(
            property_name.lower(), ("key_prop_1", None)
        )
        domain = domain or default_domain

        conditions = [f"TRY_CAST({col} AS DOUBLE) IS NOT NULL"]
        params: list[Any] = []

        if min_val is not None:
            conditions.append(f"TRY_CAST({col} AS DOUBLE) >= {min_val}")
        if max_val is not None:
            conditions.append(f"TRY_CAST({col} AS DOUBLE) <= {max_val}")
        if domain:
            conditions.append(f"domain = '{domain}'")

        sql = f"""
            SELECT entity_id, domain, name, description,
                   source, tags, key_prop_1, key_prop_2, key_prop_3,
                   TRY_CAST({col} AS DOUBLE) AS prop_val
            FROM idx
            WHERE {' AND '.join(conditions)}
            ORDER BY prop_val ASC
            LIMIT {n_results}
        """

        try:
            rows = self._con.execute(sql).fetchdf()
        except Exception as exc:
            log.warning("Property search failed: %s", exc)
            return []

        results = []
        for _, row in rows.iterrows():
            results.append(SearchResult(
                entity_id   = row["entity_id"],
                domain      = row["domain"],
                name        = row["name"],
                description = row["description"],
                source      = row["source"],
                tags        = row["tags"],
                key_prop_1  = str(row["key_prop_1"]),
                key_prop_2  = str(row["key_prop_2"]),
                key_prop_3  = str(row["key_prop_3"]),
                score       = 0.8,
                match_type  = "property",
            ))
        return results

    def search(
        self,
        query: str,
        n_results: int           = 10,
        domain_filter: str       = None,
        mode: str                = "hybrid",   # "hybrid" | "vector" | "keyword"
    ) -> list[SearchResult]:
        """
        Main search entry point. Combines vector + keyword results.

        Args:
            query:         natural-language search query
            n_results:     how many results to return
            domain_filter: restrict to one domain (optional)
            mode:          "hybrid", "vector", or "keyword"

        Returns:
            Ranked list of SearchResult objects.
        """
        if mode == "vector":
            return self.vector_search(query, n_results, domain_filter)

        if mode == "keyword":
            return self.keyword_search(query, n_results, domain_filter)

        # Hybrid: merge both, deduplicate, rerank
        vec_results = self.vector_search(query, n_results * 2, domain_filter)
        kw_results  = self.keyword_search(query, n_results * 2, domain_filter)

        merged: dict[str, SearchResult] = {}

        for r in vec_results:
            merged[r.entity_id] = r

        for r in kw_results:
            if r.entity_id in merged:
                # Boost score if found by both methods
                merged[r.entity_id].score = min(
                    merged[r.entity_id].score + 0.15, 1.0
                )
                merged[r.entity_id].match_type = "hybrid"
            else:
                merged[r.entity_id] = r

        ranked = sorted(merged.values(), key=lambda r: r.score, reverse=True)
        return ranked[:n_results]

    def cross_domain_search(
        self,
        query: str,
        n_per_domain: int = 3,
    ) -> dict[str, list[SearchResult]]:
        """
        Search across all domains and return top results per domain.

        Args:
            query:         natural-language query
            n_per_domain:  results per domain

        Returns:
            Dict {domain: [SearchResult, ...]}
        """
        all_results = self.search(query, n_results=n_per_domain * len(settings.DOMAINS) * 2)

        by_domain: dict[str, list[SearchResult]] = {d: [] for d in settings.DOMAINS}
        for r in all_results:
            bucket = by_domain.get(r.domain)
            if bucket is not None and len(bucket) < n_per_domain:
                bucket.append(r)

        # Fill any empty domains with keyword fallback
        for domain in settings.DOMAINS:
            if not by_domain[domain]:
                fallback = self.keyword_search(query, n_per_domain, domain)
                by_domain[domain] = fallback[:n_per_domain]

        return by_domain

    def stats(self) -> dict:
        """Return quick stats about the loaded index."""
        self._load_index()
        df = self._df
        return {
            "total_rows":    len(df),
            "by_domain":     df["domain"].value_counts().to_dict(),
            "by_source":     df["source"].value_counts().head(10).to_dict(),
            "chroma_vectors": self._collection.count() if self._collection else 0,
        }
