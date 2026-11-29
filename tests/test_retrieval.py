"""Retrieval quality gate (Phase 4 criteria as a test)."""
import json
from pathlib import Path

import pytest

from src.phase4_retrieval.retriever import retrieve

ITEMS = json.loads((Path(__file__).parent / "eval_questions.json").read_text(encoding="utf-8"))
IN_SCOPE = [i for i in ITEMS if "scheme" in i]


def _hit(item) -> bool:
    r = retrieve(item["q"])
    return any(c.metadata["scheme"] == item["scheme"]
               and item["section_contains"] in c.metadata["section"].lower() for c in r.chunks)


@pytest.mark.index
def test_top_k_hit_rate_at_least_90_percent():
    hits = sum(_hit(i) for i in IN_SCOPE)
    assert hits / len(IN_SCOPE) >= 0.9, f"hit rate {hits}/{len(IN_SCOPE)}"


@pytest.mark.index
@pytest.mark.parametrize("item", [i for i in ITEMS if i.get("expect_empty")], ids=lambda i: i["q"])
def test_out_of_scope_returns_nothing(item):
    r = retrieve(item["q"])
    assert not r.chunks and not r.needs_scheme


@pytest.mark.index
@pytest.mark.parametrize("item", [i for i in ITEMS if i.get("expect_needs_scheme")], ids=lambda i: i["q"])
def test_ambiguous_questions_need_scheme(item):
    assert retrieve(item["q"]).needs_scheme


@pytest.mark.index
@pytest.mark.parametrize("item", [i for i in IN_SCOPE if i["scheme"] != "HDFC Mutual Fund"],
                         ids=lambda i: i["q"])
def test_no_cross_scheme_leakage(item):
    r = retrieve(item["q"])
    if len(r.schemes) == 1:
        assert all(c.metadata["scheme"] in (r.schemes[0], "HDFC Mutual Fund") for c in r.chunks)
