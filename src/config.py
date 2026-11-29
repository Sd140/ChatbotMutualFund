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
# anything that must be written at runtime (Hugging Face model cache, the
# ChromaDB working copy) goes under RUNTIME_DIR there.
IS_SERVERLESS = bool(os.getenv("VERCEL"))
RUNTIME_DIR = Path(tempfile.gettempdir()) / "hdfc-mf-faq"
if IS_SERVERLESS:
    # Must be set before sentence-transformers / huggingface_hub are imported.
    os.environ.setdefault("HF_HOME", str(RUNTIME_DIR / "hf"))

# ---------------------------------------------------------------------------
# Corpus: the ONLY pages that may be fetched. No internal links are followed.
# ---------------------------------------------------------------------------
CORPUS = [
    {
        "doc_id": "hdfc-amc",
        "page_type": "amc",
        "scheme": "HDFC Mutual Fund",
        "url": "https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
    },
    {
        "doc_id": "hdfc-large-cap",
        "page_type": "scheme",
        "scheme": "HDFC Large Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    },
    {
        "doc_id": "hdfc-flexi-cap",
        "page_type": "scheme",
        "scheme": "HDFC Flexi Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    },
    {
        "doc_id": "hdfc-elss",
        "page_type": "scheme",
        "scheme": "HDFC ELSS Tax Saver Fund",
        "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    },
    {
        "doc_id": "hdfc-mid-cap",
        "page_type": "scheme",
        "scheme": "HDFC Mid Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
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
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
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
# Fixed links (PRD open questions 2 & 3; defaults until decided)
# ---------------------------------------------------------------------------
AMC_URL = CORPUS[0]["url"]
EDUCATION_URL = AMC_URL
FALLBACK_URL = AMC_URL
FACTSHEET_URLS = {d["scheme"]: d["url"] for d in CORPUS if d["page_type"] == "scheme"}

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
