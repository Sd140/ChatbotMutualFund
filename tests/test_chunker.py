"""Unit tests for Phase 2 chunking."""
from src import config
from src.models import Document, Section
from src.phase2_chunking.chunker import chunk_document, is_fact_section, slugify, split_text

LONG_PARAGRAPHS = "\n".join(
    f"Paragraph {i} explains how an asset management company works in some detail. "
    f"It has several sentences. This is sentence three of paragraph {i}."
    for i in range(20)
)


def make_doc(sections: list[Section]) -> Document:
    return Document(doc_id="test-doc", url="https://example.com/fund", scheme="Test Fund",
                    page_type="scheme", title="Test Fund Direct Growth",
                    sections=sections, fetched_at="2026-11-29")


def test_split_respects_chunk_size():
    pieces = split_text(LONG_PARAGRAPHS)
    assert len(pieces) > 1
    # Each piece may carry up to CHUNK_OVERLAP chars of overlap on top of CHUNK_SIZE.
    assert all(len(p) <= config.CHUNK_SIZE + config.CHUNK_OVERLAP + 1 for p in pieces)


def test_split_has_overlap():
    pieces = split_text(LONG_PARAGRAPHS)
    for prev, nxt in zip(pieces, pieces[1:]):
        first_line = nxt.split("\n")[0]
        assert first_line in prev, "next chunk should start with the tail of the previous one"


def test_split_handles_very_long_sentence():
    text = "word " * 400  # one 2000-char "sentence" with no punctuation
    pieces = split_text(text.strip())
    assert len(pieces) > 1
    assert all(len(p) <= config.CHUNK_SIZE + config.CHUNK_OVERLAP + 1 for p in pieces)


def test_fact_section_detection():
    assert is_fact_section(Section(heading="Expense ratio", text="x"))
    assert is_fact_section(Section(heading="Riskometer (risk level)", text="x"))
    assert is_fact_section(Section(heading="Minimum investment (SIP and lump sum)", text="x"))
    assert not is_fact_section(Section(heading="Investment objective", text="x"))
    assert not is_fact_section(Section(heading="How do Asset Management Company functions?", text="x"))


def test_chunks_have_prefix_metadata_and_unique_ids():
    doc = make_doc([
        Section(heading="Expense ratio", text="The expense ratio of Test Fund is 0.5%."),
        Section(heading="Exit load", text="Exit load of 1% if redeemed within 1 year."),
        Section(heading="About AMCs", text=LONG_PARAGRAPHS),
    ])
    chunks = chunk_document(doc)

    assert chunks[0].text.startswith("[Test Fund Direct Growth | Expense ratio]\n")
    assert chunks[0].metadata.chunk_type == "fact"
    assert chunks[-1].metadata.chunk_type == "prose"
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert sum(c.metadata.section == "About AMCs" for c in chunks) > 1

    for c in chunks:
        meta = c.metadata.model_dump()
        assert all(v is not None for v in meta.values()), "Chroma metadata must not contain None"
        assert c.text.startswith("[Test Fund Direct Growth | ")


def test_slugify():
    assert slugify("Minimum investment (SIP and lump sum)") == "minimum-investment-sip-and-lump-sum"
    assert slugify("???") == "section"
