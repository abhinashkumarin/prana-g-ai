"""
pipeline/generate_embeddings.py
Generates sentence-transformer embeddings for all index rows
and stores them in ChromaDB for semantic search.

Model: all-MiniLM-L6-v2 (384-dim, ~80MB, fast)
Batch: 256 rows per encode call

Usage:
    from pipeline.generate_embeddings import generate
    generate()

    python -m pipeline.generate_embeddings
"""

import logging
from pathlib import Path

import pandas as pd

from config.settings import settings

log = logging.getLogger("pipeline.generate_embeddings")
if not log.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

FINAL_PATH  = settings.UNIVERSAL_INDEX
CHROMA_DIR  = settings.CHROMA_DIR
COLLECTION  = settings.CHROMA_COLLECTION
BATCH_SIZE  = settings.EMBED_BATCH_SIZE


def _build_embed_text(row: pd.Series) -> str:
    """
    Construct a rich text string for embedding.
    Combines name + description + key props + tags for maximum semantic coverage.
    """
    parts = [
        str(row.get("name", "")),
        str(row.get("description", ""))[:600],
    ]
    for k in ["key_prop_1", "key_prop_2", "key_prop_3"]:
        v = str(row.get(k, "")).strip()
        if v and v not in ("", "None", "nan"):
            parts.append(v)
    tags = str(row.get("tags", ""))
    if tags:
        parts.append(tags.replace(",", " "))
    return " | ".join(p for p in parts if p.strip())


def _get_existing_ids(collection) -> set[str]:
    """Return set of entity_ids already stored in the ChromaDB collection."""
    try:
        result = collection.get(include=[])
        return set(result.get("ids", []))
    except Exception:
        return set()


def generate(
    index_path: Path | None = None,
    chroma_dir: Path | None = None,
    collection_name: str    = COLLECTION,
    batch_size: int         = BATCH_SIZE,
    force_reembed: bool     = False,
) -> int:
    """
    Generate embeddings for all rows in the universal index.

    Args:
        index_path:      path to universal_index_final.parquet
        chroma_dir:      ChromaDB persist directory
        collection_name: ChromaDB collection name
        batch_size:      rows per encode batch
        force_reembed:   if True, re-embed even existing rows

    Returns:
        Number of newly embedded rows.
    """
    index_path = index_path or FINAL_PATH
    chroma_dir = chroma_dir or CHROMA_DIR

    # ── Load dependencies ─────────────────────────────────────────────────────
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        log.error("sentence-transformers not installed. Run: pip install sentence-transformers")
        return 0

    try:
        import chromadb
        from chromadb.config import Settings as ChromaSettings
    except ImportError:
        log.error("chromadb not installed. Run: pip install chromadb")
        return 0

    # ── Load index ────────────────────────────────────────────────────────────
    if not index_path.exists():
        log.error("Index not found: %s — run build_index first.", index_path)
        return 0

    log.info("Loading index from %s ...", index_path)
    df = pd.read_parquet(index_path)
    log.info("Loaded %d rows", len(df))

    # ── Connect to ChromaDB ───────────────────────────────────────────────────
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    # ── Skip already-embedded rows ────────────────────────────────────────────
    if not force_reembed:
        existing_ids = _get_existing_ids(collection)
        mask         = ~df["entity_id"].isin(existing_ids)
        df_new       = df[mask].copy()
        log.info("Already embedded: %d | Remaining: %d", len(existing_ids), len(df_new))
    else:
        df_new = df.copy()
        log.info("Force re-embed: processing all %d rows", len(df_new))

    if df_new.empty:
        log.info("All rows already embedded — nothing to do.")
        return 0

    # ── Load embedding model ──────────────────────────────────────────────────
    log.info("Loading embedding model: %s ...", settings.EMBED_MODEL)
    model = SentenceTransformer(settings.EMBED_MODEL)

    # ── Embed in batches ──────────────────────────────────────────────────────
    total_embedded = 0
    rows_list = df_new.to_dict("records")

    for batch_start in range(0, len(rows_list), batch_size):
        batch = rows_list[batch_start : batch_start + batch_size]

        texts       = [_build_embed_text(r) for r in batch]
        entity_ids  = [r["entity_id"]  for r in batch]
        metadatas   = [
            {
                "domain":  r.get("domain",  ""),
                "name":    r.get("name",    "")[:100],
                "source":  r.get("source",  ""),
                "tags":    r.get("tags",    "")[:200],
            }
            for r in batch
        ]

        try:
            embeddings = model.encode(
                texts,
                batch_size=min(64, batch_size),
                show_progress_bar=False,
                normalize_embeddings=True,
            ).tolist()

            collection.add(
                ids        = entity_ids,
                embeddings = embeddings,
                documents  = [t[:1000] for t in texts],
                metadatas  = metadatas,
            )

            total_embedded += len(batch)

            pct = 100 * total_embedded / len(rows_list)
            log.info("  Embedded %d/%d rows (%.1f%%)",
                     total_embedded, len(rows_list), pct)

        except Exception as exc:
            log.warning("Batch %d–%d failed: %s",
                        batch_start, batch_start + len(batch), exc)

    log.info("Embedding complete. Total newly embedded: %d", total_embedded)
    log.info("ChromaDB collection '%s' total: %d", collection_name, collection.count())

    return total_embedded


if __name__ == "__main__":
    n = generate()
    print(f"\nNewly embedded: {n:,} rows")
