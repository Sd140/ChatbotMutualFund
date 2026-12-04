"""Phase 6 — API.

FastAPI app exposing the RAG pipeline and serving the chat UI.

  POST /api/chat   {question} -> ChatResponse
  GET  /api/meta   examples, disclaimer, last_updated, source page names
  GET  /health     status + vector count
  GET  /           chat UI (static files in public/)

Run locally: uvicorn app:app --reload --port 8000
On Vercel:   root app.py imports this app; public/ is served by Vercel's CDN.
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

PUBLIC_DIR = config.ROOT / "public"

# Display names for the citation chips in the UI.
SOURCE_NAMES = {
    "hdfc-amc": "HDFC Mutual Fund – AMC overview",
    "hdfc-large-cap": "HDFC Large Cap Fund",
    "hdfc-flexi-cap": "HDFC Flexi Cap Fund",
    "hdfc-elss": "HDFC ELSS Tax Saver Fund",
    "hdfc-mid-cap": "HDFC Mid Cap Fund",
    "hdfc-factsheet": "HDFC MF Factsheet (Oct 2026)",
    "kim-large-cap": "KIM – HDFC Large Cap Fund",
    "summary-flexi-cap": "Scheme Summary – HDFC Flexi Cap Fund",
    "kim-elss": "KIM – HDFC ELSS Tax Saver",
    "kim-mid-cap": "KIM – HDFC Mid Cap Fund",
    "groww-help-cas-cams": "Groww Help – CAS from CAMS",
    "groww-help-80c-proof": "Groww Help – 80C tax proof (ELSS)",
    "sebi-riskometer": "SEBI – Understanding the Riskometer",
    "amfi-investor-corner": "AMFI – Investor Corner",
    "sebi-investor-education": "SEBI – Investor Education",
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Warm up the embedding model and vector store so the first question is fast.
    # Never let a warm-up failure stop the app from starting (e.g. on a cold
    # serverless start); the first request will surface the real error.
    try:
        embed_query("warm up")
        count = get_collection().count()
        if count == 0:
            logger.warning("Vector store is empty: run Phases 1-3 (python scripts/ingest.py)")
        logger.info("Ready: %d vectors, LLM %s", count, config.LLM_MODEL)
    except Exception:
        logger.exception("Warm-up failed")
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


# Local / non-Vercel: serve the UI from public/. Mounted last so /api/* and
# /health take precedence. On Vercel, public/ is served by the CDN instead and
# may not be bundled into the function, so only mount when it exists.
if PUBLIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="public")
