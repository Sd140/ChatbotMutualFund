"""Phase 5 — GENERATION.

`answer(question) -> ChatResponse` is the single entry point used by the API.

Request flow (data/architecture.md §9.1):
  [1] PII check      -> pii_blocked  (nothing logged, nothing sent to the LLM)
  [2] Intent check   -> refusal (advice) | performance (returns)
  [3] Retrieval      -> no_info (needs a scheme name, or nothing relevant found)
  [4] LLM call (Groq) with retrieved context
  [5] Output check   -> no_info if invalid
  -> answer + one source_url + "Last updated from sources: <date>"
"""
from __future__ import annotations

import logging
import time
from functools import lru_cache

from groq import Groq

from src import config
from src.models import ChatResponse, Document
from src.phase4_retrieval.retriever import RetrievedChunk, detect_schemes, retrieve
from src.phase5_generation import prompts
from src.phase5_generation.guardrails import (
    classify_intent,
    detect_pii,
    parse_llm_json,
    validate_output,
)

logger = logging.getLogger("faq.generator")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _client() -> Groq:
    if not config.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not set (see .env.example)")
    return Groq(api_key=config.GROQ_API_KEY, timeout=30, max_retries=1)


@lru_cache(maxsize=1)
def corpus_last_updated() -> str | None:
    """Latest fetch date across documents, used for templated responses."""
    if not config.DOCUMENTS_FILE.exists():
        return None
    with config.DOCUMENTS_FILE.open(encoding="utf-8") as f:
        dates = [Document.model_validate_json(line).fetched_at for line in f if line.strip()]
    return max(dates) if dates else None


def _last_updated_line(date: str | None) -> str | None:
    return f"Last updated from sources: {date}" if date else None


def _templated(kind: str, text: str, source_url: str | None) -> ChatResponse:
    last = None if kind == "pii_blocked" else _last_updated_line(corpus_last_updated())
    return ChatResponse(type=kind, answer=text, source_url=source_url, last_updated=last)


def factsheet_for(question: str) -> str:
    """Official HDFC MF factsheet (covers every scheme's performance)."""
    schemes = detect_schemes(question)
    if len(schemes) == 1:
        return config.FACTSHEET_URLS.get(schemes[0], config.FACTSHEET_URL)
    return config.FACTSHEET_URL


# ---------------------------------------------------------------------------
# LLM call
# ---------------------------------------------------------------------------
def call_llm(question: str, chunks: list[RetrievedChunk]) -> dict | None:
    messages = [
        {"role": "system", "content": prompts.SYSTEM_PROMPT},
        {"role": "user", "content": prompts.build_user_message(question, chunks)},
    ]
    try:
        resp = _client().chat.completions.create(
            model=config.LLM_MODEL,
            messages=messages,
            temperature=0,
            max_tokens=400,
            response_format={"type": "json_object"},
            reasoning_effort="none",  # Qwen3 on Groq: skip <think> reasoning
        )
    except Exception as exc:  # network, rate limit, bad request
        logger.warning("LLM call failed: %s", type(exc).__name__)
        return None
    return parse_llm_json(resp.choices[0].message.content)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def answer(question: str) -> ChatResponse:
    started = time.perf_counter()
    q = (question or "").strip()[: config.MAX_QUESTION_LENGTH]
    response, schemes = _answer(q)
    logger.info("type=%s schemes=%s latency_ms=%d", response.type, schemes,
                (time.perf_counter() - started) * 1000)
    return response


def _answer(q: str) -> tuple[ChatResponse, list[str]]:
    if not q:
        return _templated("no_info", prompts.NO_INFO, config.FALLBACK_URL), []

    # [1] PII: block before anything else; the question is never logged.
    if detect_pii(q):
        return _templated("pii_blocked", prompts.PII_BLOCKED, None), []

    # [2] Intent
    intent = classify_intent(q)
    if intent == "advice":
        return _templated("refusal", prompts.REFUSAL, config.EDUCATION_URL), detect_schemes(q)
    if intent == "performance":
        return _templated("performance", prompts.PERFORMANCE, factsheet_for(q)), detect_schemes(q)

    # [3] Retrieval
    result = retrieve(q)
    if result.needs_scheme:
        return _templated("clarify", prompts.NEED_SCHEME, config.AMC_URL), result.schemes
    if not result.chunks:
        return _templated("no_info", prompts.NO_INFO, config.FALLBACK_URL), result.schemes

    # [4] LLM
    llm_json = call_llm(q, result.chunks)
    if llm_json is None:
        return _templated("no_info", prompts.SERVICE_UNAVAILABLE, config.FALLBACK_URL), result.schemes

    # [5] Output validation
    urls = list(dict.fromkeys(c.metadata["url"] for c in result.chunks))  # ordered, unique
    validated = validate_output(llm_json, urls)
    if validated is None:
        return _templated("no_info", prompts.NO_INFO, config.FALLBACK_URL), result.schemes

    text, url = validated
    fetched = next((c.metadata["fetched_at"] for c in result.chunks if c.metadata["url"] == url),
                   corpus_last_updated())
    return ChatResponse(type="answer", answer=text, source_url=url,
                        last_updated=_last_updated_line(fetched)), result.schemes
