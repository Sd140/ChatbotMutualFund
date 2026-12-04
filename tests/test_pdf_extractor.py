"""Tests for Phase 1 PDF extraction (official HDFC MF KIMs, scheme summary, factsheet).

Runs against the cached raw PDFs in storage/raw; skipped when they are absent.
"""
import re

import pytest

from src import config
from src.models import Section
from src.phase1_loading import pdf_extractor
from src.phase2_chunking.chunker import is_fact_section

if not (config.RAW_DIR / "kim-large-cap.pdf").exists():
    pytest.skip("raw PDFs not downloaded (run the loader with --fetch-only)", allow_module_level=True)

ENTRIES = {e["doc_id"]: e for e in config.CORPUS if e["source_type"].startswith("pdf")}
SCHEME_DOCS = [d for d, e in ENTRIES.items() if e["source_type"] == "pdf_scheme_doc"]
ALLOWED_SCHEMES = {"HDFC Large Cap Fund", "HDFC Flexi Cap Fund",
                   "HDFC ELSS Tax Saver Fund", "HDFC Mid Cap Fund"}
RETURNS_PATTERN = re.compile(r"\d+(\.\d+)?\s*%\s*(CAGR|returns?)", re.I)
PERFORMANCE_WORDS = re.compile(r"CAGR|sharpe|standard deviation|\bbeta\b|portfolio turnover"
                               r"|top 10 holdings|idcw history|10,000 invested", re.I)

_cache: dict[str, tuple[str, list[Section]]] = {}


def extract(doc_id: str) -> tuple[str, list[Section]]:
    if doc_id not in _cache:
        entry = ENTRIES[doc_id]
        path = config.RAW_DIR / f"{doc_id}.pdf"
        if not path.exists():
            pytest.skip(f"{path.name} not downloaded")
        _cache[doc_id] = pdf_extractor.extract(path.read_bytes(), entry)
    return _cache[doc_id]


def section(sections: list[Section], keyword: str, scheme: str | None = None) -> Section:
    for s in sections:
        if keyword.lower() in s.heading.lower() and (scheme is None or s.scheme == scheme):
            return s
    raise AssertionError(f"no section with {keyword!r} (scheme={scheme}) in "
                         f"{[s.heading for s in sections]}")


@pytest.mark.parametrize("doc_id", SCHEME_DOCS)
def test_scheme_doc_has_exit_load_for_its_scheme(doc_id):
    title, sections = extract(doc_id)
    scheme = ENTRIES[doc_id]["scheme"]
    assert title == ENTRIES[doc_id]["title"]
    assert len(sections) >= 8
    exit_load = section(sections, "exit load")
    assert is_fact_section(exit_load)
    assert scheme in exit_load.text
    assert all(s.scheme is None for s in sections)  # single-scheme docs: no overrides needed


@pytest.mark.parametrize("doc_id, expected", [
    ("kim-large-cap", "1.00%"),
    ("kim-mid-cap", "1.00%"),
    ("summary-flexi-cap", "1.00%"),
    ("kim-elss", "Nil"),
])
def test_exit_load_values(doc_id, expected):
    _, sections = extract(doc_id)
    assert expected in section(sections, "exit load").text


@pytest.mark.parametrize("doc_id, expected", [
    ("kim-large-cap", "NIFTY 100"),
    ("kim-mid-cap", "NIFTY MIDCAP 150"),
    ("summary-flexi-cap", "NIFTY 500"),
    ("kim-elss", "NIFTY 500"),
])
def test_benchmark(doc_id, expected):
    _, sections = extract(doc_id)
    assert expected in section(sections, "benchmark").text


def test_elss_lock_in_three_years():
    _, sections = extract("kim-elss")
    lock = section(sections, "lock-in")
    assert re.search(r"3 years|three years", lock.text)
    assert "Rs. 500" in section(sections, "minimum investment").text


def test_flexi_cap_summary_ter_and_min_sip():
    _, sections = extract("summary-flexi-cap")
    assert "0.74%" in section(sections, "expense ratio").text
    assert "Rs. 100" in section(sections, "minimum sip").text


def test_factsheet_scheme_overrides():
    title, sections = extract("hdfc-factsheet")
    assert title == ENTRIES["hdfc-factsheet"]["title"]
    overrides = {s.scheme for s in sections}
    assert overrides <= ALLOWED_SCHEMES | {None}
    assert ALLOWED_SCHEMES <= overrides  # every one of our 4 schemes is covered
    general = [s for s in sections if s.scheme is None]
    assert general and "October 31, 2026" in general[0].text
    for scheme in ALLOWED_SCHEMES:
        exit_load = section(sections, "exit load", scheme)
        assert scheme in exit_load.text
        assert scheme in section(sections, "expense ratio", scheme).text
    assert "Nil" in section(sections, "exit load", "HDFC ELSS Tax Saver Fund").text
    assert "3 years" in section(sections, "lock-in", "HDFC ELSS Tax Saver Fund").text


def test_headings_unique_per_document():
    # The chunker derives chunk ids from headings, so they must not repeat.
    for doc_id in ENTRIES:
        _, sections = extract(doc_id)
        headings = [s.heading for s in sections]
        assert len(headings) == len(set(headings)), doc_id


@pytest.mark.parametrize("doc_id", list(ENTRIES))
def test_no_performance_data(doc_id):
    _, sections = extract(doc_id)
    for s in sections:
        assert not RETURNS_PATTERN.search(s.text), (s.heading, s.text)
        assert not PERFORMANCE_WORDS.search(s.text), (s.heading, s.text)


def test_bad_bytes_do_not_raise():
    title, sections = pdf_extractor.extract(b"not a pdf", ENTRIES["kim-large-cap"])
    assert title == ENTRIES["kim-large-cap"]["title"]
    assert sections == []


@pytest.mark.parametrize("name, expected", [
    ("HDFC ELSS - Tax Saver Fund", "HDFC ELSS Tax Saver Fund"),
    ("HDFC ELSS Tax saver", "HDFC ELSS Tax Saver Fund"),
    ("HDFC Mid-Cap Opportunities Fund", "HDFC Mid Cap Fund"),
    ("HDFC Equity Fund", "HDFC Flexi Cap Fund"),
    ("HDFC Large & Mid Cap Fund", None),
    ("HDFC Large and Mid Cap Fund", None),
    ("HDFC Small Cap Fund", None),
    ("HDFC Multi Cap Fund", None),
])
def test_scheme_name_matching(name, expected):
    assert pdf_extractor.match_scheme(name) == expected
