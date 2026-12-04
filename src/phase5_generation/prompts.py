"""Phase 5 — prompts and fixed response templates.

Templates are the answer text only; the source link is returned separately in
ChatResponse.source_url and rendered by the UI as a citation chip.
"""
from __future__ import annotations

SYSTEM_PROMPT = """You are a facts-only FAQ assistant for HDFC Mutual Fund schemes listed on Groww.

Rules:
1. Answer ONLY from the numbered context passages. Never use outside knowledge.
2. Facts only. Never give investment advice, opinions, recommendations, or say whether to buy, sell, hold, or switch.
3. Never state, calculate, or compare returns or performance.
4. Answer in at most 3 short sentences. Use the full scheme name. Quote numbers exactly as written in the context (e.g. 0.73%, ₹100, 3 years).
5. If the context does not contain the answer, set "answer" to exactly NOT_FOUND.
6. Choose exactly one source_url: the source_url of the passage that best supports your answer, copied exactly.
7. Sources differ in date. For current values that change over time (expense ratio, NAV, fund size/AUM, fund managers), prefer the "Groww scheme page" passage. Use official AMC documents (KIM, scheme summary, factsheet) for scheme terms and policies, and investor-education or help pages for general concepts and how-to steps. If an official document gives an older figure, do not mix it with the current one.

Respond with JSON only, in this format:
{"answer": "<at most 3 sentences or NOT_FOUND>", "source_url": "<one source_url from the context>"}"""


SOURCE_KINDS = {
    "scheme": "Groww scheme page",
    "amc": "Groww AMC page",
    "document": "official HDFC MF document",
    "help": "statement help page",
    "education": "investor-education page (AMFI/SEBI)",
}


def build_user_message(question: str, chunks: list) -> str:
    """`chunks` are RetrievedChunk objects from Phase 4."""
    blocks = []
    for i, chunk in enumerate(chunks, 1):
        meta = chunk.metadata
        kind = SOURCE_KINDS.get(meta.get("page_type", ""), "source")
        blocks.append(f"[{i}] source_url: {meta['url']} | source: {kind} | "
                      f"section: {meta['section']}\n{chunk.text}")
    context = "\n\n".join(blocks)
    return f"Question: {question}\n\nContext:\n{context}"


# ---------------------------------------------------------------------------
# Fixed templates (each <= 3 sentences)
# ---------------------------------------------------------------------------
REFUSAL = (
    "I can only share factual information about HDFC Mutual Fund schemes, not investment advice "
    "or recommendations. For guidance on what suits you, please consult a SEBI-registered "
    "investment adviser. You can learn more about investing in mutual funds at the link below."
)

PERFORMANCE = (
    "I don't calculate, quote or compare returns. "
    "Please check HDFC Mutual Fund's official factsheet at the link below for performance details."
)

PII_BLOCKED = (
    "For your security, please don't share personal details like PAN, Aadhaar, account numbers, "
    "OTPs, email addresses or phone numbers. I can only answer general questions about HDFC "
    "Mutual Fund schemes."
)

NO_INFO = (
    "I couldn't find that in my official sources. I can answer factual questions about expense "
    "ratio, exit load, minimum SIP, lock-in, riskometer, benchmark and fund managers for HDFC "
    "Large Cap, Flexi Cap, ELSS Tax Saver and Mid Cap funds, and how to get your statements."
)

NEED_SCHEME = (
    "Which fund do you mean: HDFC Large Cap, HDFC Flexi Cap, HDFC ELSS Tax Saver or HDFC Mid Cap "
    "Fund? Please include the fund name in your question."
)

SERVICE_UNAVAILABLE = (
    "Sorry, I couldn't generate an answer right now. Please try again in a moment."
)
