"""Phase 4 — RETRIEVAL.

Given a user question, returns the most relevant chunks from ChromaDB.

Steps (see data/architecture.md §8):
  1. Detect which scheme(s) the question is about (alias match).
  2. Embed the question with the same model as Phase 3.
  3. Vector search (top-k). If schemes were detected, restrict results to those
     schemes plus the AMC page, so near-identical facts from other schemes
     (e.g. every fund's "Exit load" chunk) cannot win.
  4. Drop chunks below MIN_SIMILARITY; an empty result means "out of scope".
  5. Flag questions that need a scheme but don't name one ("What is the exit
     load?"), so Phase 5 can ask which fund the user means instead of guessing.

Run (ad-hoc): python -m src.phase4_retrieval.retriever "exit load of mid cap"
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field

from src import config
from src.phase3_embedding.embedder import embed_query, get_collection

# Facts that differ per scheme: asking for one without naming a scheme is ambiguous.
SCHEME_SPECIFIC_FACTS = re.compile(
    r"\b(expense ratio|ter|exit load|sip|lump ?sum|minimum (investment|amount)|nav|benchmark|"
    r"riskometer|risk (level|rating)|fund manager|aum|fund size|lock[- ]?in|stamp duty|"
    r"objective)\b",
    re.IGNORECASE,
)
# Questions clearly about the AMC itself are never ambiguous.
AMC_LEVEL = re.compile(
    r"\b(amc|asset management company|fund house|ceo|cio|managing director|trustee|sponsor|"
    r"compliance officer|investor service officer|incorporat\w*|headquarter\w*|address)\b",
    re.IGNORECASE,
)


# Common MF abbreviations MiniLM doesn't understand; expanded before embedding.
ABBREVIATIONS = {
    r"\bter\b": "total expense ratio (TER)",
    r"\baum\b": "assets under management (AUM) fund size",
    r"\bnav\b": "net asset value (NAV)",
    r"\bfm\b": "fund manager",
}


def expand_query(question: str) -> str:
    expanded = question
    for pattern, replacement in ABBREVIATIONS.items():
        expanded = re.sub(pattern, replacement, expanded, flags=re.IGNORECASE)
    return expanded


@dataclass
class RetrievedChunk:
    chunk_id: str
    text: str
    metadata: dict
    similarity: float


@dataclass
class RetrievalResult:
    question: str
    chunks: list[RetrievedChunk] = field(default_factory=list)
    schemes: list[str] = field(default_factory=list)
    needs_scheme: bool = False
    best_similarity: float = 0.0  # before thresholding, for tuning/debugging


def detect_schemes(question: str) -> list[str]:
    q = question.lower()
    found = []
    for scheme, aliases in config.SCHEME_ALIASES.items():
        if any(re.search(rf"\b{re.escape(alias)}\b", q) for alias in aliases):
            found.append(scheme)
    return found


# Concept / definition questions ("What is an exit load?", "What does Very High
# risk mean?") are answered from the investor-education sources and never need
# a scheme, even though they mention a scheme-specific fact.
CONCEPT_QUESTION = re.compile(
    r"\bwhat (is|are) (a|an)\b|\bwhat does\b|\bmean(s|ing)?\b|\bexplain\b|"
    r"\bdefin(e|ition)\b|\blevels?\b|\bin general\b|\bhow (is|are) .* (calculated|decided|measured)\b",
    re.IGNORECASE,
)


def needs_scheme(question: str, schemes: list[str]) -> bool:
    if schemes or AMC_LEVEL.search(question) or CONCEPT_QUESTION.search(question):
        return False
    return bool(SCHEME_SPECIFIC_FACTS.search(question))


def _where(schemes: list[str]) -> dict | None:
    if not schemes:
        return None
    # The named scheme(s), AMC-level content (Groww AMC page, factsheet intro)
    # and scheme-agnostic help / education pages — never another scheme.
    clauses = [{"scheme": s} for s in schemes] + [{"scheme": "HDFC Mutual Fund"},
                                                  {"scheme": "General"}]
    return {"$or": clauses}


def retrieve(question: str, top_k: int = config.TOP_K,
             min_similarity: float = config.MIN_SIMILARITY) -> RetrievalResult:
    question = question.strip()
    schemes = detect_schemes(question)
    result = RetrievalResult(question=question, schemes=schemes,
                             needs_scheme=needs_scheme(question, schemes))
    if result.needs_scheme:
        return result

    res = get_collection().query(
        query_embeddings=[embed_query(expand_query(question))],
        n_results=top_k,
        where=_where(schemes),
        include=["documents", "metadatas", "distances"],
    )
    hits = [
        RetrievedChunk(chunk_id=cid, text=doc, metadata=meta, similarity=round(1 - dist, 4))
        for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0],
                                        res["metadatas"][0], res["distances"][0])
    ]
    result.best_similarity = hits[0].similarity if hits else 0.0
    result.chunks = [h for h in hits if h.similarity >= min_similarity]
    return result


def main() -> int:
    question = " ".join(sys.argv[1:]) or "What is the exit load of HDFC Mid Cap Fund?"
    r = retrieve(question)
    print(f"Q: {question}")
    print(f"schemes={r.schemes} needs_scheme={r.needs_scheme} best={r.best_similarity:.3f}")
    for c in r.chunks:
        print(f"  [{c.similarity:.3f}] {c.metadata['scheme']} | {c.metadata['section']}")
    if not r.chunks and not r.needs_scheme:
        print("  (no chunks above threshold → no_info)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
