"""Phase 3 — EMBEDDING.

Embeds every chunk from `chunks.jsonl` (Phase 2) with all-MiniLM-L6-v2 and
stores the vectors in a persistent ChromaDB collection.

Embeddings are computed explicitly here (sentence-transformers) and handed to
Chroma, rather than using Chroma's built-in embedding function, so the
Embedding stage stays visible and swappable. Phase 4 reuses `embed_query` and
`get_collection` so query and document vectors always come from the same model.

Run: python -m src.phase3_embedding.embedder
"""
from __future__ import annotations

import shutil
import sys
from functools import lru_cache
from pathlib import Path

from src import config  # first: sets HF_HOME on serverless before HF libs load

import chromadb  # noqa: E402
from chromadb.config import Settings  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402

from src.models import Chunk  # noqa: E402

SMOKE_QUERY = "exit load of HDFC Mid Cap Fund"


# ---------------------------------------------------------------------------
# Embedding model (singleton)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def get_model() -> SentenceTransformer:
    return SentenceTransformer(config.EMBEDDING_MODEL)


def embed_texts(texts: list[str], show_progress: bool = True) -> list[list[float]]:
    return get_model().encode(texts, batch_size=32, normalize_embeddings=True,
                              show_progress_bar=show_progress).tolist()


def embed_query(text: str) -> list[float]:
    return get_model().encode([text], normalize_embeddings=True,
                              show_progress_bar=False)[0].tolist()


# ---------------------------------------------------------------------------
# Vector store
# ---------------------------------------------------------------------------
def chroma_path() -> Path:
    """Where the Chroma client should open the store.

    Locally: storage/chroma. On serverless (read-only filesystem): the index
    bundled in storage/chroma is copied once per container into the writable
    temp dir, because SQLite/Chroma need write access even for reads.
    """
    if not config.IS_SERVERLESS:
        config.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        return config.CHROMA_DIR
    working = config.RUNTIME_DIR / "chroma"
    if not working.exists() and config.CHROMA_DIR.exists():
        working.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(config.CHROMA_DIR, working)
    working.mkdir(parents=True, exist_ok=True)
    return working


@lru_cache(maxsize=1)
def get_client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(chroma_path()),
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
    client = get_client()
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
