"""Run the full ingestion pipeline: Phase 1 LOADING -> Phase 2 CHUNKING -> Phase 3 EMBEDDING.

Run:
    python scripts/ingest.py              # fetch live pages
    python scripts/ingest.py --use-cache  # reuse storage/raw/*.html
"""
import argparse
import sys
import time
from pathlib import Path

# Allow `python scripts/ingest.py` from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.phase1_loading import loader  # noqa: E402
from src.phase2_chunking import chunker  # noqa: E402
from src.phase3_embedding import embedder  # noqa: E402


def banner(text: str) -> None:
    print(f"\n{'━' * 60}\n  {text}\n{'━' * 60}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the RAG index from the 5 corpus pages.")
    parser.add_argument("--use-cache", action="store_true", help="reuse storage/raw/*.html")
    args = parser.parse_args()

    started = time.perf_counter()

    banner("STAGE 1/3 · LOADING  — fetch 15 official sources (HTML + PDF) → documents.jsonl")
    documents = loader.run(use_cache=args.use_cache)

    banner("STAGE 2/3 · CHUNKING — sections → fact + prose chunks → chunks.jsonl")
    chunks = chunker.run()

    banner("STAGE 3/3 · EMBEDDING — all-MiniLM-L6-v2 → ChromaDB")
    count = embedder.run()

    banner(f"DONE in {time.perf_counter() - started:.1f}s · "
           f"{len(documents)} documents → {len(chunks)} chunks → {count} vectors")
    print("  Retrieval and generation (Stages 4–5) run per question in the API.\n"
          "  Start it with: uvicorn src.api.main:app --port 8000\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
