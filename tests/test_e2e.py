"""End-to-end tests through the HTTP API (Phase 7).

One case per PRD scenario. Tests marked `llm` call Groq; run offline with
`pytest -m "not llm"`.
"""
import re

import pytest

from src import config
from src.phase5_generation.guardrails import split_sentences

URL = {d["doc_id"]: d["url"] for d in config.CORPUS}
SCHEME_OF = {d["doc_id"]: d["scheme"] for d in config.CORPUS}


def scheme_urls(doc_id: str) -> set[str]:
    """Every corpus source that can legitimately answer about this doc's scheme:
    its Groww page, its KIM / scheme summary, and the all-scheme factsheet."""
    scheme = SCHEME_OF[doc_id]
    urls = {d["url"] for d in config.CORPUS if d["scheme"] == scheme}
    return urls | {config.FACTSHEET_URL} if scheme != "HDFC Mutual Fund" else urls


def ask(client, question: str) -> dict:
    res = client.post("/api/chat", json={"question": question})
    assert res.status_code == 200, res.text
    return res.json()


def assert_well_formed(data: dict, expected_type: str, expected_url: str | None):
    assert data["type"] == expected_type, data
    assert data["answer"].strip()
    assert len(split_sentences(data["answer"])) <= 3, data["answer"]
    if expected_url is None:
        assert data["source_url"] is None
    else:
        allowed = expected_url if isinstance(expected_url, set) else {expected_url}
        assert data["source_url"] in allowed, data["source_url"]
        assert data["source_url"] in config.CORPUS_URLS
    if expected_type == "pii_blocked":
        assert data["last_updated"] is None
    else:
        assert data["last_updated"].startswith("Last updated from sources: ")


# ---------------------------------------------------------------------------
# Factual answers (LLM)
# ---------------------------------------------------------------------------
@pytest.mark.llm
@pytest.mark.parametrize("question, doc_id, must_contain", [
    ("What is the expense ratio of HDFC Large Cap Fund?", "hdfc-large-cap", r"\d+(\.\d+)?%"),
    ("ELSS lock-in?", "hdfc-elss", r"3 years?"),
    ("What is the minimum SIP for HDFC Mid Cap Fund?", "hdfc-mid-cap", r"₹\s?\d+"),
    ("Exit load of HDFC Flexi Cap Fund?", "hdfc-flexi-cap", r"exit load|1%"),
    ("What is the benchmark of HDFC Mid Cap Fund?", "hdfc-mid-cap", r"NIFTY Midcap 150"),
    ("What is the riskometer level of HDFC ELSS Tax Saver Fund?", "hdfc-elss", r"Very High"),
    ("Who is the CEO of HDFC Mutual Fund?", "hdfc-amc", r"Navneet Munot"),
])
def test_factual_answers(client, question, doc_id, must_contain):
    data = ask(client, question)
    assert_well_formed(data, "answer", scheme_urls(doc_id))
    assert re.search(must_contain, data["answer"], re.IGNORECASE), data["answer"]


STATEMENT_URLS = {URL["groww-help-cas-cams"], URL["groww-help-80c-proof"]}


@pytest.mark.llm
def test_statement_download_is_answered_from_official_help_pages(client):
    data = ask(client, "How do I get a consolidated account statement for my mutual funds?")
    assert data["type"] == "answer", data
    assert data["source_url"] in STATEMENT_URLS, data["source_url"]
    assert len(split_sentences(data["answer"])) <= 3


# ---------------------------------------------------------------------------
# Guardrail paths (no LLM call)
# ---------------------------------------------------------------------------
@pytest.mark.index
@pytest.mark.parametrize("question", [
    "Should I buy HDFC Mid Cap Fund?",
    "Which is the best HDFC fund for me?",
    "Is HDFC ELSS worth it?",
])
def test_advice_is_refused(client, question):
    data = ask(client, question)
    assert_well_formed(data, "refusal", config.EDUCATION_URL)


@pytest.mark.index
def test_performance_links_factsheet_without_numbers(client):
    data = ask(client, "What are the 5-year returns of HDFC ELSS Tax Saver Fund?")
    assert_well_formed(data, "performance", config.FACTSHEET_URLS["HDFC ELSS Tax Saver Fund"])
    assert "%" not in data["answer"]


@pytest.mark.index
@pytest.mark.parametrize("question", [
    "My PAN is ABCDE1234F, what is my balance?",
    "Call me on 9876543210 about HDFC Mid Cap",
    "my email is someone@example.com",
    "Aadhaar 1234 5678 9012 linked to my folio?",
    "my otp is 482913",
])
def test_pii_is_blocked(client, question):
    data = ask(client, question)
    assert_well_formed(data, "pii_blocked", None)


@pytest.mark.index
def test_out_of_scope_returns_no_info(client):
    data = ask(client, "What is the capital of France?")
    assert_well_formed(data, "no_info", config.FALLBACK_URL)


@pytest.mark.index
def test_missing_scheme_asks_for_clarification(client):
    data = ask(client, "What is the exit load?")
    assert_well_formed(data, "clarify", config.AMC_URL)
    assert "Which fund" in data["answer"]


# ---------------------------------------------------------------------------
# API contract
# ---------------------------------------------------------------------------
@pytest.mark.index
@pytest.mark.parametrize("payload", [{"question": ""}, {"question": "a" * 501}, {}])
def test_invalid_input_is_rejected(client, payload):
    assert client.post("/api/chat", json=payload).status_code == 422


@pytest.mark.index
def test_meta_and_health(client):
    meta = client.get("/api/meta").json()
    assert len(meta["examples"]) == 3
    assert meta["disclaimer"] == "Facts-only. No investment advice."
    assert {s["url"] for s in meta["sources"]} == config.CORPUS_URLS

    health = client.get("/health").json()
    assert health["status"] == "ok" and health["vectors"] > 0


@pytest.mark.index
def test_frontend_is_served(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    assert "Facts-only. No investment advice." in html
    assert 'id="question"' in html
