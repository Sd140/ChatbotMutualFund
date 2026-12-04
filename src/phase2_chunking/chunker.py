"""Phase 2 — CHUNKING.

Turns `documents.jsonl` (Phase 1) into small, self-describing chunks in
`chunks.jsonl`.

Strategy (see data/architecture.md §6): section-aware chunking with fact chunks.
  * Fact sections (expense ratio, exit load, minimum investment, lock-in,
    riskometer, benchmark, fund manager, AUM, NAV) -> one chunk each, so a
    question about one fact retrieves exactly that fact for the right scheme.
  * Prose sections -> kept whole if <= SECTION_SPLIT_THRESHOLD chars, otherwise
    split recursively (paragraph -> sentence -> words) and packed into
    ~CHUNK_SIZE-char chunks with ~CHUNK_OVERLAP chars of overlap.
  * Every chunk gets a contextual prefix "[<page title> | <section>]" so that
    near-identical text (e.g. "Exit load of 1%...") stays tied to its scheme.

Run: python -m src.phase2_chunking.chunker
"""
from __future__ import annotations

import re
import sys
from collections import Counter

from src import config
from src.models import Chunk, ChunkMetadata, Document, Section

FACT_KEYWORDS = (
    "expense ratio", "exit load", "minimum investment", "minimum sip", "lump sum",
    "lock-in", "riskometer", "risk level", "benchmark", "fund manager",
    "fund size", "aum", "nav",
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"


def is_fact_section(section: Section) -> bool:
    heading = section.heading.lower()
    return any(re.search(rf"\b{re.escape(kw)}\b", heading) for kw in FACT_KEYWORDS)


def _split_long(unit: str, size: int) -> list[str]:
    """Split a single paragraph that exceeds `size`: sentences first, then words."""
    if len(unit) <= size:
        return [unit]
    pieces: list[str] = []
    for sentence in _SENTENCE_SPLIT.split(unit):
        if len(sentence) <= size:
            pieces.append(sentence)
            continue
        words, current = sentence.split(), ""
        for word in words:
            if current and len(current) + 1 + len(word) > size:
                pieces.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if current:
            pieces.append(current)
    return pieces


def _tail(text: str, n: int) -> str:
    """Last ~n chars of text, starting at a word boundary."""
    if n <= 0 or len(text) <= n:
        return text if n > 0 else ""
    cut = text[-n:]
    space = cut.find(" ")
    return cut[space + 1:] if space != -1 else cut


def split_text(text: str, size: int = config.CHUNK_SIZE,
               overlap: int = config.CHUNK_OVERLAP) -> list[str]:
    """Recursive split (paragraph -> sentence -> words), packed with overlap."""
    units: list[str] = []
    for paragraph in (p.strip() for p in text.split("\n")):
        if paragraph:
            units.extend(_split_long(paragraph, size))

    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n{unit}" if current else unit
        if len(candidate) <= size:
            current = candidate
            continue
        if current:
            chunks.append(current)
            carry = _tail(current, overlap)
            current = f"{carry}\n{unit}" if carry and len(carry) + 1 + len(unit) <= size + overlap else unit
        else:
            current = unit
    if current:
        chunks.append(current)
    return chunks


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------
def chunk_document(doc: Document) -> list[Chunk]:
    chunks: list[Chunk] = []
    used_ids: set[str] = set()
    for section in doc.sections:
        fact = is_fact_section(section)
        # Sections are kept whole when short; long ones (incl. long fact
        # sections from PDFs) are split so every chunk stays embeddable.
        if len(section.text) <= config.SECTION_SPLIT_THRESHOLD:
            bodies = [section.text]
        else:
            bodies = split_text(section.text)

        # Multi-scheme documents (the factsheet) tag sections with their own
        # scheme; it goes into the metadata filter and the contextual prefix.
        scheme = section.scheme or doc.scheme
        context = doc.title if not section.scheme else f"{doc.title} | {section.scheme}"
        base_id = f"{doc.doc_id}::{slugify(section.scheme or '')}{'::' if section.scheme else ''}" \
                  f"{slugify(section.heading)}"

        for n, body in enumerate(bodies):
            label = section.heading if len(bodies) == 1 else f"{section.heading} (part {n + 1})"
            chunk_id = f"{base_id}::{n}"
            k = 1
            while chunk_id in used_ids:  # same heading twice in one document
                k += 1
                chunk_id = f"{base_id}-{k}::{n}"
            used_ids.add(chunk_id)
            chunks.append(Chunk(
                chunk_id=chunk_id,
                text=f"[{context} | {label}]\n{body}",
                metadata=ChunkMetadata(
                    url=doc.url,
                    scheme=scheme,
                    page_type=doc.page_type,
                    section=section.heading,
                    fetched_at=doc.fetched_at,
                    chunk_index=len(chunks),
                    chunk_type="fact" if fact else "prose",
                ),
            ))
    return chunks


def load_documents() -> list[Document]:
    with config.DOCUMENTS_FILE.open(encoding="utf-8") as f:
        return [Document.model_validate_json(line) for line in f if line.strip()]


def run() -> list[Chunk]:
    print("=== Phase 2: CHUNKING ===")
    if not config.DOCUMENTS_FILE.exists():
        raise FileNotFoundError(f"{config.DOCUMENTS_FILE} not found; run Phase 1 first.")

    all_chunks: list[Chunk] = []
    for doc in load_documents():
        doc_chunks = chunk_document(doc)
        all_chunks.extend(doc_chunks)
        kinds = Counter(c.metadata.chunk_type for c in doc_chunks)
        print(f"  ✔ {doc.title}: {len(doc_chunks)} chunks "
              f"({kinds['fact']} fact, {kinds['prose']} prose)")

    ids = [c.chunk_id for c in all_chunks]
    duplicates = [i for i, count in Counter(ids).items() if count > 1]
    if duplicates:
        raise ValueError(f"Duplicate chunk ids: {duplicates}")

    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    with config.CHUNKS_FILE.open("w", encoding="utf-8") as f:
        for chunk in all_chunks:
            f.write(chunk.model_dump_json() + "\n")
    print(f"Wrote {len(all_chunks)} chunks to {config.CHUNKS_FILE.relative_to(config.ROOT)}")
    return all_chunks


def main() -> int:
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
