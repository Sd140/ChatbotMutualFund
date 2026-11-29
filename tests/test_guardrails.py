"""Unit tests for Phase 5 guardrails (no network / LLM needed)."""
import pytest

from src import config
from src.phase5_generation.guardrails import (
    classify_intent,
    detect_pii,
    limit_sentences,
    parse_llm_json,
    split_sentences,
    validate_output,
)

LARGE_CAP = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
MID_CAP = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"


# ---------------------------------------------------------------------------
# PII
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text, kind", [
    ("My PAN is ABCDE1234F", "PAN"),
    ("pan abcde1234f please check", "PAN"),
    ("Aadhaar 1234 5678 9012", "Aadhaar"),
    ("aadhaar: 123456789012", "Aadhaar"),
    ("call me on 9876543210", "Phone"),
    ("my number is +91 98765 43210", "Phone"),
    ("email me at a.b@example.com", "Email"),
    ("my otp is 482913", "OTP"),
    ("OTP: 4829", "OTP"),
    ("account 123456789012345", "Account number"),
])
def test_pii_detected(text, kind):
    assert kind in detect_pii(text)


@pytest.mark.parametrize("text", [
    "What is the minimum SIP for HDFC Mid Cap? Is it 100?",
    "Exit load of 1% if redeemed within 1 year",
    "ELSS has a lock-in of 3 years",
    "Expense ratio is 0.77%",
    "Fund size is ₹1,00,687.07 Cr",
    "NAV as of 27-Nov-2026 is ₹232.01",
    "What is the scheme code 118989?",
    "SEBI registration MF/044/00/6",
    "Minimum SIP of ₹500 for HDFC ELSS Tax Saver Fund",
])
def test_pii_negatives(text):
    assert detect_pii(text) == []


# ---------------------------------------------------------------------------
# Intent
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text, intent", [
    ("Should I buy HDFC Mid Cap?", "advice"),
    ("Which is the best HDFC fund?", "advice"),
    ("Is HDFC ELSS worth it?", "advice"),
    ("Should I sell my HDFC Large Cap units now?", "advice"),
    ("Which fund should I choose for my portfolio?", "advice"),
    ("Is it safe to invest in HDFC Mid Cap Fund?", "advice"),
    ("Can you recommend a good tax saving fund?", "advice"),
    ("What are the 5-year returns of HDFC ELSS?", "performance"),
    ("Compare returns of large cap and mid cap", "performance"),
    ("How has HDFC Flexi Cap performed?", "performance"),
    ("What is the CAGR of HDFC Mid Cap Fund?", "performance"),
    ("Exit load of ELSS?", "factual"),
    ("What is the expense ratio of HDFC Large Cap Fund?", "factual"),
    ("How can I invest in HDFC mutual funds on Groww?", "factual"),
    ("Who is the fund manager of HDFC Mid Cap Fund?", "factual"),
    ("What is the lock-in period of HDFC ELSS Tax Saver Fund?", "factual"),
    ("What is the benchmark of HDFC Flexi Cap?", "factual"),
])
def test_intent(text, intent):
    assert classify_intent(text) == intent


# ---------------------------------------------------------------------------
# Output handling
# ---------------------------------------------------------------------------
def test_split_sentences_keeps_abbreviations_and_decimals():
    text = "Mr. Setalvad manages the fund. Its NAV is ₹232.01. The expense ratio is 0.73%. Extra."
    assert split_sentences(text) == [
        "Mr. Setalvad manages the fund.", "Its NAV is ₹232.01.",
        "The expense ratio is 0.73%.", "Extra.",
    ]


def test_limit_sentences():
    assert limit_sentences("One. Two. Three. Four. Five.") == "One. Two. Three."


def test_parse_llm_json_variants():
    assert parse_llm_json('{"answer": "x", "source_url": "u"}')["answer"] == "x"
    assert parse_llm_json('<think>hmm</think>{"answer": "x"}')["answer"] == "x"
    assert parse_llm_json('```json\n{"answer": "x"}\n```')["answer"] == "x"
    assert parse_llm_json("not json") is None
    assert parse_llm_json(None) is None


def test_validate_output_accepts_good_answer():
    out = validate_output({"answer": "The expense ratio is 0.99%.", "source_url": LARGE_CAP}, [LARGE_CAP])
    assert out == ("The expense ratio is 0.99%.", LARGE_CAP)


def test_validate_output_replaces_bad_url_with_top_chunk():
    out = validate_output({"answer": "Fact.", "source_url": "https://evil.example.com"}, [MID_CAP, LARGE_CAP])
    assert out[1] == MID_CAP
    # A corpus URL that wasn't retrieved is also replaced.
    out = validate_output({"answer": "Fact.", "source_url": config.AMC_URL}, [MID_CAP])
    assert out[1] == MID_CAP


@pytest.mark.parametrize("answer", [
    "NOT_FOUND",
    "",
    "You should invest in this fund.",
    "I recommend the mid cap fund.",
    "The fund delivered 18% annual returns.",
    "Its CAGR is 15%.",
])
def test_validate_output_rejects(answer):
    assert validate_output({"answer": answer, "source_url": MID_CAP}, [MID_CAP]) is None


def test_validate_output_truncates_to_three_sentences():
    out = validate_output({"answer": "A. B. C. D.", "source_url": MID_CAP}, [MID_CAP])
    assert out[0] == "A. B. C."
