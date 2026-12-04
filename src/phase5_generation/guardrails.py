"""Phase 5 — guardrails (input checks and output validation).

Input side (run before retrieval / LLM, deterministic and cheap):
  * detect_pii      -> block PAN, Aadhaar, phone, email, OTP, account numbers
  * classify_intent -> "advice" | "performance" | "factual"

Output side (run on the LLM's JSON):
  * validate_output -> enforce one corpus citation, <= 3 sentences, and no
                       advice / return claims.
"""
from __future__ import annotations

import json
import re

from src import config

# ---------------------------------------------------------------------------
# PII detection (architecture.md §9.2)
# ---------------------------------------------------------------------------
PII_PATTERNS: dict[str, re.Pattern] = {
    "PAN": re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE),
    "Aadhaar": re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),
    "Phone": re.compile(r"(?:\+91[\s-]?|\b0)?\b[6-9]\d{4}[\s-]?\d{5}\b"),
    "Email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "OTP": re.compile(r"\b(?:otp|one[\s-]?time[\s-]?password|verification code)\b\D{0,15}\d{4,8}\b",
                      re.IGNORECASE),
    "Account number": re.compile(r"\b\d{9,18}\b"),
}


def detect_pii(text: str) -> list[str]:
    """Return the PII types found in `text` (empty list if none)."""
    return [name for name, pattern in PII_PATTERNS.items() if pattern.search(text)]


# ---------------------------------------------------------------------------
# Intent classification (architecture.md §9.3)
# ---------------------------------------------------------------------------
PERFORMANCE_PATTERNS = re.compile(
    r"\b(returns?|cagr|xirr|performance|performed|performing|outperform\w*|"
    r"how much (will|would|can) i (earn|get|make)|past (\d+ )?years?|nav (growth|history)|"
    r"grow(n|th)? (of|in) (my )?(money|investment)|beat(s)? the (market|index|benchmark)|"
    r"(profit|gains?) (of|in|from|on) (the |this |my )?(fund|scheme|investment))\b",
    re.IGNORECASE,
)
ADVICE_PATTERNS = re.compile(
    r"\b(should (i|we|one|you)|shall i|recommend\w*|suggest\w*|advice|advise|"
    r"best|better|worth|top (\d+ )?(funds?|schemes?)|"
    r"good (fund|investment|option|choice|time|idea|buy)|"
    r"which (fund|scheme|one)\b.*\b(choose|pick|invest|buy|go for|prefer)|"
    r"(buy|sell|hold|exit|redeem|switch)\s+(now|or|it|this|my)|"
    r"is it (safe|good|wise|right|okay|ok)|safe (to|for)|"
    r"my portfolio|portfolio (allocation|mix)|allocate|how much (should|to) invest|"
    r"will (it|the fund|nav|this)\b.*\b(go up|rise|fall|grow|increase|decrease|crash))\b",
    re.IGNORECASE,
)


def classify_intent(text: str) -> str:
    """'performance' is checked first so 'compare returns' goes to the factsheet link."""
    if PERFORMANCE_PATTERNS.search(text):
        return "performance"
    if ADVICE_PATTERNS.search(text):
        return "advice"
    return "factual"


# ---------------------------------------------------------------------------
# Output validation (architecture.md §9.5)
# ---------------------------------------------------------------------------
_ABBREVIATIONS = ("mr", "ms", "mrs", "dr", "ltd", "rs", "no", "sc", "vs", "etc", "inc", "co", "approx")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z₹\"'(])")
BANNED_OUTPUT = re.compile(
    r"\b(should (you|i|we)|(you|we|investors) (should|must|ought to) (invest|buy|sell|hold|consider|switch|redeem)|"
    r"i (would )?recommend|we recommend|you may consider|good (fund|investment) for|"
    r"cagr|xirr|outperform\w*|returned|annuali[sz]ed returns?)\b|\d+(\.\d+)?\s*%\s*(annual\w*\s*)?returns?",
    re.IGNORECASE,
)
_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def split_sentences(text: str) -> list[str]:
    parts = _SENTENCE_BOUNDARY.split(text.strip())
    sentences: list[str] = []
    for part in parts:
        last_word = sentences[-1].rstrip(".").split()[-1].lower() if sentences else ""
        if sentences and last_word in _ABBREVIATIONS:
            sentences[-1] = f"{sentences[-1]} {part}"
        else:
            sentences.append(part)
    return [s.strip() for s in sentences if s.strip()]


def limit_sentences(text: str, max_sentences: int = 3) -> str:
    return " ".join(split_sentences(text)[:max_sentences])


def parse_llm_json(raw: str | None) -> dict | None:
    if not raw:
        return None
    cleaned = _THINK_BLOCK.sub("", raw).strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return data if isinstance(data, dict) else None


def validate_output(llm_json: dict | None, retrieved_urls: list[str]) -> tuple[str, str] | None:
    """Return (answer, source_url) if the LLM output is usable, else None.

    `retrieved_urls` is ordered by relevance (top chunk first).
    """
    if not llm_json or not retrieved_urls:
        return None
    answer = str(llm_json.get("answer") or "").strip()
    if not answer or "NOT_FOUND" in answer.upper():
        return None
    if BANNED_OUTPUT.search(answer):
        return None

    url = str(llm_json.get("source_url") or "").strip()
    if url not in config.CORPUS_URLS or url not in retrieved_urls:
        url = retrieved_urls[0]

    return limit_sentences(answer, 3), url
