"""Phase 3 — EMBEDDING.

Embeds every chunk from `chunks.jsonl` (Phase 2) with all-MiniLM-L6-v2 and
stores the vectors in a persistent ChromaDB collection.

The model runs through ONNX Runtime (ChromaDB's bundled ONNX export of
all-MiniLM-L6-v2: same weights, 256-token truncation, L2-normalised 384-dim
vectors) instead of PyTorch/sentence-transformers. That keeps the deployed
dependencies small enough for a serverless function.

Embeddings are still computed explicitly here and handed to Chroma (the
collection has no embedding function), so the Embedding stage stays visible
and swappable. Phase 4 reuses `embed_query` and `get_collection` so query and
document vectors always come from the same model.

Run: python -m src.phase3_embedding.embedder
"""
from __future__ import annotations

import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

from src import config
from src.models import Chunk

SMOKE_QUERY = "exit load of HDFC Mid Cap Fund"
BATCH_SIZE = 32


# ---------------------------------------------------------------------------
# Embedding model (singleton)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def get_model() -> ONNXMiniLM_L6_V2:
    # CPU provider only: deterministic, and avoids CoreML/GPU differences
    # between a Mac (ingest) and Linux (Vercel) producing different vectors.
    model = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
    if config.EMBEDDING_CACHE_DIR is not None:
        # The model (~80 MB) is downloaded on first use; on serverless the only
        # writable place is the temp dir.
        model.DOWNLOAD_PATH = config.EMBEDDING_CACHE_DIR
    return model


def embed_texts(texts: list[str], show_progress: bool = True) -> list[list[float]]:
    model = get_model()
    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]
        vectors.extend(v.tolist() for v in model(batch))
        if show_progress:
            print(f"    embedded {min(start + BATCH_SIZE, len(texts))}/{len(texts)}")
    return vectors


def embed_query(text: str) -> list[float]:
    return get_model()([text])[0].tolist()


# ---------------------------------------------------------------------------
# Vector store
# ---------------------------------------------------------------------------
def chroma_path(write: bool = False) -> Path:
    """Where the Chroma client should open the store.

    write=True (ingestion): storage/chroma itself, which is the committed index.
    write=False (serving): a private working copy in the temp dir. Chroma and
    SQLite write to the store even when only reading, and the deployed
    filesystem is read-only, so serving never opens storage/chroma directly.
    This also keeps the committed index unchanged by local runs and tests.
    """
    if write:
        config.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        return config.CHROMA_DIR

    source_db = config.CHROMA_DIR / "chroma.sqlite3"
    if not source_db.exists():  # no index built yet
        empty = config.RUNTIME_DIR / "chroma-empty"
        empty.mkdir(parents=True, exist_ok=True)
        return empty

    stat = source_db.stat()
    working = config.RUNTIME_DIR / f"chroma-{stat.st_mtime_ns}-{stat.st_size}"
    if not working.exists():
        config.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        staging = config.RUNTIME_DIR / f".chroma-staging-{os.getpid()}"
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(config.CHROMA_DIR, staging)
        try:
            staging.rename(working)
        except OSError:  # another process created it first
            shutil.rmtree(staging, ignore_errors=True)
        # Drop working copies of older index versions.
        for old in config.RUNTIME_DIR.glob("chroma-*"):
            if old != working and old.name != "chroma-empty":
                shutil.rmtree(old, ignore_errors=True)
    return working


@lru_cache(maxsize=2)
def get_client(write: bool = False) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(chroma_path(write)),
                                     settings=Settings(anonymized_telemetry=False))


def wipe_store() -> None:
    """Delete the on-disk vector store entirely.

    Chroma's delete_collection() leaves the old HNSW segment folder behind, so a
    full rebuild wipes the directory instead. Only safe before a client is open
    in this process (i.e. from the ingestion CLI, not the running API).
    """
    if get_client.cache_info().currsize:
        raise RuntimeError("wipe_store() must run before the Chroma client is opened")
    shutil.rmtree(config.CHROMA_DIR, ignore_errors=True)


def get_collection(reset: bool = False):
    """reset=True: open the committed store for writing and empty the
    collection (ingestion). Otherwise: open the serving working copy."""
    client = get_client(write=reset)
    if reset:
        try:
            client.delete_collection(config.COLLECTION_NAME)
        except Exception:  # collection did not exist yet
            pass
    return client.get_or_create_collection(
        name=config.COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,  # we always pass our own embeddings
    )


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def load_chunks() -> list[Chunk]:
    with config.CHUNKS_FILE.open(encoding="utf-8") as f:
        return [Chunk.model_validate_json(line) for line in f if line.strip()]


def smoke_test(collection, query: str = SMOKE_QUERY, k: int = 3) -> list[dict]:
    res = collection.query(query_embeddings=[embed_query(query)], n_results=k,
                           include=["metadatas", "distances"])
    hits = []
    for meta, dist in zip(res["metadatas"][0], res["distances"][0]):
        hits.append({"scheme": meta["scheme"], "section": meta["section"],
                     "similarity": round(1 - dist, 3)})
    return hits


def run() -> int:
    print("=== Phase 3: EMBEDDING ===")
    if not config.CHUNKS_FILE.exists():
        raise FileNotFoundError(f"{config.CHUNKS_FILE} not found; run Phase 2 first.")

    chunks = load_chunks()
    print(f"  Model: {config.EMBEDDING_MODEL}")
    vectors = embed_texts([c.text for c in chunks])
    dim = len(vectors[0])
    print(f"  Embedded {len(vectors)} chunks, vector dimension {dim}")

    if get_client.cache_info().currsize == 0:
        wipe_store()  # clean rebuild, no orphaned segment folders
    collection = get_collection(reset=True)
    collection.upsert(
        ids=[c.chunk_id for c in chunks],
        embeddings=vectors,
        documents=[c.text for c in chunks],
        metadatas=[c.metadata.model_dump() for c in chunks],
    )
    count = collection.count()
    print(f"  Collection '{config.COLLECTION_NAME}' at "
          f"{config.CHROMA_DIR.relative_to(config.ROOT)}: {count} vectors "
          f"(space={collection.metadata.get('hnsw:space')})")

    print(f"\n  Smoke query: \"{SMOKE_QUERY}\"")
    for i, hit in enumerate(smoke_test(collection), 1):
        print(f"    {i}. [{hit['similarity']:.3f}] {hit['scheme']} | {hit['section']}")

    if count != len(chunks):
        raise RuntimeError(f"Collection has {count} vectors but there are {len(chunks)} chunks")
    return count


def main() -> int:
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
