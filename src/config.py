"""Central configuration for the HDFC Mutual Fund FAQ Assistant.

Every tunable value lives here so each RAG phase reads from one place.
"""
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# ---------------------------------------------------------------------------
# Runtime environment
# ---------------------------------------------------------------------------
# Vercel sets VERCEL=1. Its filesystem is read-only except the temp dir, so
# anything written at runtime (the ONNX model download, the ChromaDB working
# copy) goes under RUNTIME_DIR there.
IS_SERVERLESS = bool(os.getenv("VERCEL"))
RUNTIME_DIR = Path(tempfile.gettempdir()) / "hdfc-mf-faq"
# None = ChromaDB's default model cache (~/.cache/chroma/onnx_models).
EMBEDDING_CACHE_DIR = RUNTIME_DIR / "onnx_models" / "all-MiniLM-L6-v2" if IS_SERVERLESS else None

# ---------------------------------------------------------------------------
# Corpus: the ONLY pages that may be fetched. No internal links are followed.
# ---------------------------------------------------------------------------
CORPUS = [
    {
        "doc_id": "hdfc-amc",
        "source_type": "groww_amc",
        "page_type": "amc",
        "scheme": "HDFC Mutual Fund",
        "url": "https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
    },
    {
        "doc_id": "hdfc-large-cap",
        "source_type": "groww_scheme",
        "page_type": "scheme",
        "scheme": "HDFC Large Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    },
    {
        "doc_id": "hdfc-flexi-cap",
        "source_type": "groww_scheme",
        "page_type": "scheme",
        "scheme": "HDFC Flexi Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    },
    {
        "doc_id": "hdfc-elss",
        "source_type": "groww_scheme",
        "page_type": "scheme",
        "scheme": "HDFC ELSS Tax Saver Fund",
        "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    },
    {
        "doc_id": "hdfc-mid-cap",
        "source_type": "groww_scheme",
        "page_type": "scheme",
        "scheme": "HDFC Mid Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    },
    # --- Official HDFC Mutual Fund documents (PDF) ---------------------------
    {
        "doc_id": "hdfc-factsheet",
        "source_type": "pdf_factsheet",
        "page_type": "document",
        "scheme": "HDFC Mutual Fund",
        "title": "HDFC MF Factsheet (October 2026)",
        "url": "https://files.hdfcfund.com/s3fs-public/2026-11/HDFC%20MF%20Factsheet%20-%2031st%20Oct%202026.pdf",
    },
    {
        "doc_id": "kim-large-cap",
        "source_type": "pdf_scheme_doc",
        "page_type": "document",
        "scheme": "HDFC Large Cap Fund",
        "title": "Key Information Memorandum – HDFC Large Cap Fund (May 2025)",
        "url": "https://files.hdfcfund.com/s3fs-public/KIM/2025-05/KIM%20-%20HDFC%20Large%20Cap%20Fund%20dated%20May%2030%2C%202025.pdf",
    },
    {
        "doc_id": "summary-flexi-cap",
        "source_type": "pdf_scheme_doc",
        "page_type": "document",
        "scheme": "HDFC Flexi Cap Fund",
        "title": "Scheme Summary Document – HDFC Flexi Cap Fund (Aug 2026)",
        "url": "https://files.hdfcfund.com/s3fs-public/scheme_summary/2026-08/HDFCEQ_1786689286.pdf",
    },
    {
        "doc_id": "kim-elss",
        "source_type": "pdf_scheme_doc",
        "page_type": "document",
        "scheme": "HDFC ELSS Tax Saver Fund",
        "title": "Key Information Memorandum – HDFC ELSS Tax Saver (June 2024)",
        "url": "https://files.hdfcfund.com/s3fs-public/KIM/2024-06/KIM%20-%20HDFC%20ELSS%20Tax%20saver%20dated%20June%2028%2C%202024.pdf",
    },
    {
        "doc_id": "kim-mid-cap",
        "source_type": "pdf_scheme_doc",
        "page_type": "document",
        "scheme": "HDFC Mid Cap Fund",
        "title": "Key Information Memorandum – HDFC Mid Cap Fund (Nov 2025)",
        "url": "https://files.hdfcfund.com/s3fs-public/KIM/2025-11/KIM%20-%20HDFC%20Mid%20Cap%20Fund%20dated%20November%2021%2C%202025_1.pdf",
    },
    # --- Statements (how-to pages) -------------------------------------------
    {
        "doc_id": "groww-help-cas-cams",
        "source_type": "html",
        "page_type": "help",
        "scheme": "General",
        "title": "Groww Help – Consolidated Account Statement (CAS) from CAMS",
        "url": "https://groww.in/help/mutual-funds/mf-track-and-switch/how-to-generate-my-consolidated-account-statement--cas--from-the-cams-website--60",
    },
    {
        "doc_id": "groww-help-80c-proof",
        "source_type": "html",
        "page_type": "help",
        "scheme": "General",
        "title": "Groww Help – Tax proof for Section 80C (ELSS statement)",
        "url": "https://groww.in/help/my-account/ma-others/where-can-i-get-the-tax-proof-for-section-80c",
    },
    # --- Investor education (regulator / industry body) ----------------------
    {
        "doc_id": "sebi-riskometer",
        "source_type": "html",
        "page_type": "education",
        "scheme": "General",
        "title": "SEBI – Understanding the Riskometer",
        "url": "https://investor.sebi.gov.in/riskometer.html",
    },
    {
        "doc_id": "amfi-investor-corner",
        "source_type": "html",
        "page_type": "education",
        "scheme": "General",
        "title": "AMFI – Investor Corner",
        "url": "https://www.amfiindia.com/investor",
    },
    {
        "doc_id": "sebi-investor-education",
        "source_type": "html",
        "page_type": "education",
        "scheme": "General",
        "title": "SEBI – Investor Education Reading Material",
        "url": "https://investor.sebi.gov.in/iematerial.html",
    },
]
CORPUS_URLS = {d["url"] for d in CORPUS}

SCHEME_ALIASES = {
    "HDFC Large Cap Fund": ["large cap", "largecap", "large-cap", "bluechip", "top 100"],
    "HDFC Flexi Cap Fund": ["flexi cap", "flexicap", "flexi-cap", "flexi", "equity fund"],
    "HDFC ELSS Tax Saver Fund": ["elss", "tax saver", "taxsaver", "tax saving"],
    "HDFC Mid Cap Fund": ["mid cap", "midcap", "mid-cap"],
}

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
EMBEDDING_MODEL = "all-MiniLM-L6-v2 (ONNX, via ChromaDB)"
LLM_MODEL = "qwen/qwen3.8-27b"  # confirm with: python -m scripts.check_groq
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# ---------------------------------------------------------------------------
# Chunking (Phase 2)
# ---------------------------------------------------------------------------
CHUNK_SIZE = 500
CHUNK_OVERLAP = 80
SECTION_SPLIT_THRESHOLD = 800

# ---------------------------------------------------------------------------
# Retrieval (Phase 4)
# ---------------------------------------------------------------------------
COLLECTION_NAME = "hdfc_mf_faq"
TOP_K = 4
# Tuned in Phase 4 (scripts/eval_retrieval.py): out-of-scope best ≤ 0.17,
# in-scope best ≥ 0.58, so 0.35 sits in the middle of the gap.
MIN_SIMILARITY = 0.35

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
RAW_DIR = ROOT / "storage" / "raw"
PROCESSED_DIR = ROOT / "storage" / "processed"
CHROMA_DIR = ROOT / "storage" / "chroma"
DOCUMENTS_FILE = PROCESSED_DIR / "documents.jsonl"
CHUNKS_FILE = PROCESSED_DIR / "chunks.jsonl"

# ---------------------------------------------------------------------------
# Fixed links (PRD open questions 2 & 3)
# ---------------------------------------------------------------------------
_BY_ID = {d["doc_id"]: d for d in CORPUS}
AMC_URL = _BY_ID["hdfc-amc"]["url"]
FALLBACK_URL = AMC_URL
# Refusals link to the regulator/industry investor-education hub.
EDUCATION_URL = _BY_ID["amfi-investor-corner"]["url"]
# Performance questions link to the official HDFC MF factsheet (all schemes).
FACTSHEET_URL = _BY_ID["hdfc-factsheet"]["url"]
FACTSHEET_URLS = {d["scheme"]: FACTSHEET_URL for d in CORPUS if d["page_type"] == "scheme"}

# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
EXAMPLE_QUESTIONS = [
    "What is the expense ratio of HDFC Large Cap Fund?",
    "What is the lock-in period of HDFC ELSS Tax Saver Fund?",
    "What is the minimum SIP amount for HDFC Mid Cap Fund?",
]
DISCLAIMER = "Facts-only. No investment advice."
MAX_QUESTION_LENGTH = 500
