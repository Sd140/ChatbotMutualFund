"""Phase 6 — API.

FastAPI app exposing the RAG pipeline and serving the chat UI.

  POST /api/chat   {question} -> ChatResponse
  GET  /api/meta   examples, disclaimer, last_updated, source page names
  GET  /health     status + vector count
  GET  /           frontend (static files)

Run: uvicorn src.api.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src import config
from src.models import ChatRequest, ChatResponse
from src.phase3_embedding.embedder import embed_query, get_collection
from src.phase5_generation.generator import answer, corpus_last_updated

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(message)s")
logging.getLogger("faq").setLevel(logging.INFO)
logger = logging.getLogger("faq.api")

FRONTEND_DIR = config.ROOT / "frontend"

# Display names for the citation chips in the UI.
SOURCE_NAMES = {
    "hdfc-amc": "HDFC Mutual Fund – AMC overview",
    "hdfc-large-cap": "HDFC Large Cap Fund",
    "hdfc-flexi-cap": "HDFC Flexi Cap Fund",
    "hdfc-elss": "HDFC ELSS Tax Saver Fund",
    "hdfc-mid-cap": "HDFC Mid Cap Fund",
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Warm up the embedding model and vector store so the first question is fast.
    embed_query("warm up")
    count = get_collection().count()
    if count == 0:
        logger.warning("Vector store is empty: run Phases 1-3 (python scripts/ingest.py)")
    logger.info("Ready: %d vectors, LLM %s", count, config.LLM_MODEL)
    yield


app = FastAPI(title="HDFC Mutual Fund FAQ Assistant", version="1.0.0", lifespan=lifespan)


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    # Sync endpoint: FastAPI runs it in a worker thread, so the blocking
    # embedding + Groq calls don't stall the event loop.
    return answer(request.question)


@app.get("/api/meta")
def meta() -> dict:
    return {
        "examples": config.EXAMPLE_QUESTIONS,
        "disclaimer": config.DISCLAIMER,
        "last_updated": corpus_last_updated(),
        "max_question_length": config.MAX_QUESTION_LENGTH,
        "sources": [{"url": d["url"], "name": SOURCE_NAMES.get(d["doc_id"], d["scheme"])}
                    for d in config.CORPUS],
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "vectors": get_collection().count(), "llm": config.LLM_MODEL}


# Mounted last so /api/* and /health take precedence.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
