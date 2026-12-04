"""Tests for the Phase 1 HTML extractor (help / education pages).

Runs against the downloaded copies in storage/raw/; skipped if they are missing.
"""
import re

import pytest

from src import config
from src.phase1_loading.html_extractor import extract

if not (config.RAW_DIR / "groww-help-cas-cams.html").exists():
    pytest.skip("raw HTML pages not downloaded (storage/raw/)", allow_module_level=True)

HTML_ENTRIES = {e["doc_id"]: e for e in config.CORPUS if e["source_type"] == "html"}


def _run(doc_id: str):
    entry = HTML_ENTRIES[doc_id]
    raw = (config.RAW_DIR / f"{doc_id}.html").read_bytes()
    return extract(raw, entry)


def _all_text(sections) -> str:
    return "\n".join(f"{s.heading}\n{s.text}" for s in sections)


@pytest.mark.parametrize("doc_id", sorted(HTML_ENTRIES))
def test_every_page_has_clean_sections(doc_id):
    title, sections = _run(doc_id)
    assert title == HTML_ENTRIES[doc_id]["title"]
    assert sections, f"{doc_id}: no sections"
    for s in sections:
        assert s.heading.strip() and s.text.strip()
        assert "<script" not in s.text.lower() and "<div" not in s.text.lower()
        assert "__next" not in s.text.lower()
        assert len(re.findall(r"\blog ?in\b", s.text, re.I)) <= 1, "nav junk: Login"
        assert "View All" not in s.text and "Download the App" not in s.text
        assert s.heading.lower() not in {"overview", "introduction", "details"}


@pytest.mark.parametrize("doc_id", sorted(HTML_ENTRIES))
def test_deterministic(doc_id):
    assert _run(doc_id) == _run(doc_id)


def test_groww_cas_page_has_cams_steps():
    _, sections = _run("groww-help-cas-cams")
    assert len(sections) == 1
    text = _all_text(sections)
    assert "CAMS" in text and "CAS" in text
    assert re.search(r"^1\. Visit the official CAMS website", text, re.M)
    assert re.search(r"^\s+- Password: PAN number in uppercase", text, re.M)  # nested list kept
    assert "PDF" in text and "button below" not in text


def test_groww_80c_page_has_elss_steps():
    _, sections = _run("groww-help-80c-proof")
    text = _all_text(sections)
    assert "80C" in text and "ELSS" in text
    assert "Mutual Fund - Capital Gains" in text and "Download" in text
    assert re.search(r"^1\. Go to your profile", text, re.M)


def test_groww_help_dispatch_is_by_url_not_doc_id():
    entry = dict(HTML_ENTRIES["groww-help-80c-proof"], doc_id="some-other-groww-help-page")
    raw = (config.RAW_DIR / "groww-help-80c-proof.html").read_bytes()
    _, sections = extract(raw, entry)
    assert "ELSS" in _all_text(sections)


def test_sebi_riskometer_levels():
    _, sections = _run("sebi-riskometer")
    headings = [s.heading for s in sections]
    assert "What is the riskometer (SEBI)" in headings
    levels = next(s for s in sections if s.heading == "Riskometer risk levels (SEBI)")
    for level in ("Low Risk", "Low to Moderate", "Moderate Risk", "Moderately High",
                  "High Risk", "Very High"):
        assert level in levels.text
    assert "Very High Risk: Red" in _all_text(sections)


def test_amfi_investor_corner_topics_and_disclaimer():
    _, sections = _run("amfi-investor-corner")
    text = _all_text(sections)
    assert "Knowledge Centre" in text and "Expense Ratio" in text
    assert "subject to market risk" in text
    # Link-only blocks (Investor Awareness Program cards) are dropped.
    assert not any("Awareness" in s.heading for s in sections)


def test_sebi_mutual_fund_modules():
    _, sections = _run("sebi-investor-education")
    mf = [s for s in sections if "mutual fund" in s.heading.lower()]
    assert mf
    assert "Mutual Funds for Beginners" in mf[0].text
    assert "Introduction to Mutual Funds Investing" in mf[0].text
