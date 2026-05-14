"""
backfill_chroma_missing.py
Finds all rows in universal_index_final.parquet that are NOT yet
embedded in ChromaDB, and embeds them in batches.

Run after any merge/update that adds new rows to the index:
    python backfill_chroma_missing.py

Progress is saved every 1000 rows so it can be safely interrupted.
"""

import logging
import time
from pathlib import Path

import pandas as pd

from config.settings import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(settings.LOG_DIR / "backfill.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("backfill")

BATCH_SIZE  = settings.EMBED_BATCH_SIZE
INDEX_PATH  = settings.UNIVERSAL_INDEX
CHROMA_DIR  = settings.CHROMA_DIR
COLLECTION  = settings.CHROMA_COLLECTION


def _build_text(row: dict) -> str:
    """Build embedding text from row fields."""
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


def main():
    # ── Load dependencies ─────────────────────────────────────────────────────
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        log.error("pip install sentence-transformers")
        return

    try:
        import chromadb
        from chromadb.config import Settings as CS
    except ImportError:
        log.error("pip install chromadb")
        return

    # ── Load index ────────────────────────────────────────────────────────────
    if not INDEX_PATH.exists():
        log.error("Index not found: %s — run pipeline first.", INDEX_PATH)
        return

    log.info("Loading index: %s", INDEX_PATH)
    df = pd.read_parquet(INDEX_PATH)
    log.info("Index rows: %d", len(df))

    # ── Connect ChromaDB ──────────────────────────────────────────────────────
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client     = chromadb.PersistentClient(
        path     = str(CHROMA_DIR),
        settings = CS(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(
        name     = COLLECTION,
        metadata = {"hnsw:space": "cosine"},
    )

    # ── Find missing rows ─────────────────────────────────────────────────────
    try:
        existing = set(collection.get(include=[])["ids"])
    except Exception:
        existing = set()

    missing_df = df[~df["entity_id"].isin(existing)]
    log.info("Already in ChromaDB: %d | Missing: %d",
             len(existing), len(missing_df))

    if missing_df.empty:
        log.info("Nothing to backfill — all rows already embedded.")
        return

    # ── Load model ────────────────────────────────────────────────────────────
    log.info("Loading embedding model: %s", settings.EMBED_MODEL)
    model = SentenceTransformer(settings.EMBED_MODEL)

    # ── Embed in batches ──────────────────────────────────────────────────────
    rows_list    = missing_df.to_dict("records")
    total        = len(rows_list)
    embedded     = 0
    failed       = 0

    for batch_start in range(0, total, BATCH_SIZE):
        batch      = rows_list[batch_start : batch_start + BATCH_SIZE]
        texts      = [_build_text(r) for r in batch]
        ids        = [r["entity_id"] for r in batch]
        metadatas  = [
            {
                "domain": r.get("domain", ""),
                "name":   r.get("name",   "")[:100],
                "source": r.get("source", ""),
                "tags":   r.get("tags",   "")[:200],
            }
            for r in batch
        ]

        try:
            vecs = model.encode(
                texts,
                batch_size          = min(64, BATCH_SIZE),
                show_progress_bar   = False,
                normalize_embeddings= True,
            ).tolist()

            collection.add(
                ids        = ids,
                embeddings = vecs,
                documents  = [t[:1000] for t in texts],
                metadatas  = metadatas,
            )
            embedded += len(batch)

        except Exception as exc:
            log.warning("Batch %d–%d failed: %s", batch_start,
                        batch_start + len(batch), exc)
            failed += len(batch)

        pct = 100 * embedded / total
        log.info("  Embedded %d/%d (%.1f%%) | failed: %d",
                 embedded, total, pct, failed)

    log.info("Backfill complete. Newly embedded: %d | Failed: %d", embedded, failed)
    log.info("ChromaDB total vectors: %d", collection.count())


if __name__ == "__main__":
    main()
