# HDFC Mutual Fund FAQ Assistant (Groww)

A small **facts-only** RAG chatbot that answers questions about four HDFC Mutual Fund schemes (expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, fund managers and more), using **only** five public Groww pages. Every answer cites exactly one source link and ends with "Last updated from sources: <date>". It never gives investment advice.

**Live demo:** https://chatbotmutualfund.vercel.app

### Submission deliverables

| # | Deliverable | Where |
|---|---|---|
| 1 | Working prototype | https://chatbotmutualfund.vercel.app |
| 2 | Source list (15 official URLs) | [SOURCES.md](SOURCES.md) and [sources.csv](sources.csv) |
| 3 | README: setup, scope, known limits | This file: [Scope](#scope), [Setup](#setup), [Known limitations](#known-limitations) |
| 4 | Sample Q&A (10 queries, answers and links) | [SAMPLE_QA.md](SAMPLE_QA.md) |
| 5 | Disclaimer snippet used in the UI | [DISCLAIMER.md](DISCLAIMER.md) |

| Document | What it covers |
|---|---|
| [data/PRD.md](data/PRD.md) | Requirements, constraints, acceptance criteria |
| [data/architecture.md](data/architecture.md) | Components, data flow, guardrails |
| [data/Implementation.md](data/Implementation.md) | Phase-by-phase build plan and tracker |

## Scope

- **AMC:** HDFC Mutual Fund.
- **Schemes (all Direct Plan – Growth):** HDFC Large Cap Fund, HDFC Flexi Cap Fund, HDFC ELSS Tax Saver Fund, HDFC Mid Cap Fund.
- **Question types covered:** expense ratio, exit load, minimum SIP / lump sum, ELSS lock-in, riskometer, benchmark, fund managers, AUM, NAV, and AMC facts (fund house, CEO, CIO, trustees).
- **Out of scope:** investment advice or recommendations (refused with an educational link), returns and performance (the bot links to the scheme page instead of quoting figures), and personal account data or PII (PAN, Aadhaar, account numbers, OTP, email, phone are blocked and never stored).

---

## How it works

Each RAG stage is its own module and can be run on its own:

```
INGESTION (offline, `python scripts/ingest.py`)
  1. LOADING    src/phase1_loading/loader.py      5 Groww URLs → documents.jsonl
  2. CHUNKING   src/phase2_chunking/chunker.py    fact + prose chunks → chunks.jsonl
  3. EMBEDDING  src/phase3_embedding/embedder.py  all-MiniLM-L6-v2 (ONNX) → ChromaDB

QUERY (online, per question, FastAPI)
     guardrails   PII block → advice / performance check
  4. RETRIEVAL  src/phase4_retrieval/retriever.py scheme filter + top-4 + relevance cutoff
  5. GENERATION src/phase5_generation/            Groq (qwen/qwen3.8-27b) + output validation
  6. API + UI   src/api/main.py, public/          chat UI at http://localhost:8000
```

**Corpus** (nothing else is fetched; links are never followed):

| Page | URL |
|---|---|
| AMC overview | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| HDFC Large Cap Fund | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Flexi Cap Fund | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| HDFC ELSS Tax Saver Fund | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| HDFC Mid Cap Fund | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

These five pages power the live bot today. The full list of 15 official sources is in [SOURCES.md](SOURCES.md) / [sources.csv](sources.csv); sources 6–15 (HDFC MF factsheet and scheme PDFs, CAMS and Groww Help statement pages, AMFI/SEBI education pages) are being ingested.

## Setup

Requires Python 3.11+ (developed on 3.12).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt   # runtime deps + ingestion, uvicorn, pytest
# or, with uv: uv sync   (installs from pyproject.toml / uv.lock, dev group included)

cp .env.example .env        # then set GROQ_API_KEY (https://console.groq.com/keys)
python -m scripts.check_groq   # confirms the key works and the model is available
```

The embedding model (~80 MB, ONNX) is downloaded on first use to `~/.cache/chroma/onnx_models/`. PyTorch is not needed.

## Run

```bash
python scripts/ingest.py                      # build the index (live fetch, ~10 s)
python scripts/ingest.py --use-cache          # rebuild from saved pages, no network
uvicorn app:app --port 8000                   # open http://localhost:8000
```

The built index (`storage/processed/documents.jsonl` and `storage/chroma/`) is committed so deployments can serve it without re-fetching. Only ingestion writes `storage/chroma/`; the API serves from a working copy in the temp dir, so running the app or tests never modifies the committed index. After re-running ingest, commit those files to update the deployed data.

Terminal-only alternative: `python -m scripts.ask "What is the exit load of HDFC Mid Cap Fund?"`

### Inspecting each stage

```bash
python -m src.phase1_loading.loader --use-cache && python -m scripts.inspect_documents
python -m src.phase2_chunking.chunker           && python -m scripts.inspect_chunks
python -m src.phase3_embedding.embedder
python -m scripts.eval_retrieval                # retrieval hit rate + similarity gap
python -m src.phase4_retrieval.retriever "ELSS lock-in"
```

## Tests

```bash
pytest                  # everything (105 tests; LLM tests call Groq)
pytest -m "not llm"     # offline: no Groq calls
```

| File | Covers |
|---|---|
| `tests/test_chunker.py` | chunk sizes, overlap, prefixes, unique IDs |
| `tests/test_guardrails.py` | PII patterns, intent rules, sentence limit, output validation |
| `tests/test_retrieval.py` | ≥ 90% top-4 hit rate, out-of-scope rejection, ambiguity, no cross-scheme leakage |
| `tests/test_e2e.py` | every PRD scenario through `POST /api/chat`, API contract, UI served |

Tests marked `index` are skipped until `scripts/ingest.py` has been run; `llm` tests also need `GROQ_API_KEY`.

## Demo script (about 3 minutes)

1. **Ingestion:** `python scripts/ingest.py --use-cache` shows the three stage banners: Loading → Chunking → Embedding.
2. **Start the UI:** `uvicorn app:app --port 8000` and open http://localhost:8000. Point out the welcome line, the 3 example questions and "Facts-only. No investment advice."
3. **Facts:** click each example card. Each answer is ≤ 3 sentences, with a **Source** chip linking to the scheme page and a "Last updated from sources" line.
4. **More facts:** "Exit load of HDFC Flexi Cap?", "Riskometer and benchmark of HDFC Mid Cap Fund?", "Who manages HDFC ELSS?"
5. **Advice is refused:** "Should I buy HDFC Mid Cap Fund?" shows the "Not investment advice" box with an educational link.
6. **No performance claims:** "What were the 3-year returns of HDFC ELSS?" points to the scheme page, with no numbers.
7. **Ambiguity:** "What is the exit load?" asks which fund you mean.
8. **Privacy:** type "My PAN is ABCDE1234F". The page blocks it before sending, and the server blocks it as well.
9. **Out of scope:** "What is the capital of France?" gets the "Not in sources" reply.

## PRD acceptance criteria

| Criterion (PRD §10) | Status | Evidence |
|---|---|---|
| Only the 5 URLs are loaded; no internal links followed | ✅ | `loader.py` iterates `config.CORPUS` only; request log shows 5 URLs + robots.txt |
| Loading, Chunking, Embedding, Retrieval are separate modules | ✅ | `src/phase1_loading` … `src/phase4_retrieval`; `scripts/ingest.py` stage banners |
| Answers ≤ 3 sentences, one corpus link, "Last updated from sources" | ✅ | `test_e2e.py::test_factual_answers` |
| Buy/sell questions get a polite refusal with an educational link | ✅ | `test_e2e.py::test_advice_is_refused` |
| Return questions get a link, not numbers | ✅ | `test_e2e.py::test_performance_links_factsheet_without_numbers` |
| PII (PAN, Aadhaar, account no., OTP, email, phone) rejected and not stored | ✅ | `test_guardrails.py`, `test_e2e.py::test_pii_is_blocked`; the question is never logged or sent to the LLM |
| UI: welcome line, 3 examples, facts-only note, disclaimer, input at bottom | ✅ | `public/`; `test_e2e.py::test_frontend_is_served`; checked in a browser at desktop and 375 px, light and dark |

## Design notes

- **Facts come from structured page data.** Groww embeds each page's data as JSON (`__NEXT_DATA__`); the loader reads facts from it instead of scraping visible text. Returns, rankings, pros/cons and holdings are deliberately **not loaded**, so the bot cannot repeat performance numbers.
- **Fact chunks + contextual prefixes.** Each key fact is its own small chunk, labelled `[<fund> | <section>]`, so "exit load of Mid Cap" can't match Large Cap's near-identical chunk.
- **Scheme filter.** When a question names a fund, retrieval only searches that fund's chunks and the AMC page.
- **Layered guardrails.** Regex checks for PII and intent run before retrieval (instant, with no LLM call). The LLM prompt forbids advice and return figures, and a final output check enforces ≤ 3 sentences, a valid corpus link and no advice or return wording.
- **Response types:** `answer`, `refusal`, `performance`, `pii_blocked`, `no_info`, `clarify`.

## Deploying to Vercel

The repo follows Vercel's FastAPI layout:

| File | Role on Vercel |
|---|---|
| `api/index.py` | Serverless function: exposes the FastAPI `app` (works with any framework preset) |
| `vercel.json` | Rewrites `/api/*` and `/health` to the function; bundles `src/` and the index; 60 s max duration |
| `app.py` | Same `app` for local runs (`uvicorn app:app`) and for Vercel's FastAPI preset |
| `public/` | Chat UI (`index.html`, `styles.css`, `app.js`), served from Vercel's CDN at `/` |
| `pyproject.toml` | Runtime dependencies (what Vercel installs, using uv; preferred over `requirements.txt`); a `dev` group for local tools; excludes chromadb's unused `kubernetes` dependency |
| `uv.lock` | Locked versions for the uv install |
| `requirements.txt` | Same runtime dependencies for pip installs (ingestion, uvicorn and pytest live in `requirements-dev.txt`) |
| `.python-version` | Python 3.12 |
| `.vercelignore` | Keeps tests, scripts, docs and raw pages out of the function bundle |
| `storage/chroma`, `storage/processed/documents.jsonl` | Pre-built index, bundled with the function |

Runtime behavior on Vercel (`VERCEL=1`):
- The filesystem is read-only, so the bundled ChromaDB index is copied into the temp dir on cold start, and the ONNX embedding model is downloaded to the temp dir (`config.EMBEDDING_CACHE_DIR`).
- Set **`GROQ_API_KEY`** in Vercel → Project → Settings → Environment Variables. `.env` is not deployed.

**Bundle size.** Vercel's Python function limit is 500 MB. The first deploy failed at 5.77 GB because sentence-transformers pulled in PyTorch and CUDA libraries. Embeddings now run the same all-MiniLM-L6-v2 model through ChromaDB's ONNX export (identical retrieval scores and eval results), dev-only packages stay out of the runtime dependencies, and `kubernetes` is excluded, bringing the estimated Linux bundle to about 338 MB.

**Cold-start caveat.** The ONNX model is not in the bundle: each new container downloads it (~80 MB) to the temp dir on its first question, which slows that one request. Warm containers reuse it.

## Known limitations

- **Statement downloads:** none of the 5 ingested pages explains how to download account or capital-gains statements (PRD open question 1). The official sources for this, the CAMS capital-gains statement page and the Groww Help Centre P&L statement page (sources 11–12 in [SOURCES.md](SOURCES.md)), are now identified and pending ingestion; until then the live bot answers "not in sources".
- **Factsheet and educational links:** the 5 ingested pages have no factsheet link, so performance questions link to the scheme page and refusals link to the AMC overview. The HDFC MF factsheet (source 6) and AMFI/SEBI education pages (sources 13–15) are now identified and pending ingestion; until then those links stay as they are. Both are set in `src/config.py` (`FACTSHEET_URLS`, `EDUCATION_URL`).
- **hdfcfund.com blocks automated access:** its HTML scheme pages return HTTP 403 to scripted requests, so official HDFC information is taken from its published PDFs (factsheet, KIMs, scheme summary) on `files.hdfcfund.com`.
- **One link per answer:** a comparison such as "expense ratio of Large Cap vs Mid Cap" is answered correctly but cites only one of the two pages.
- **General "how do I start a SIP?"** questions without a fund name are treated as needing a scheme and get the "which fund?" reply.
- **Freshness:** data is as of the last ingest. Re-run `python scripts/ingest.py` to refresh it.
- **Rule-based intent detection** can miss unusual phrasings of advice requests; the LLM prompt and output check are the backstop.

## Project layout

```
├── data/                 PRD, architecture, implementation plan
├── src/
│   ├── config.py         all settings (URLs, models, thresholds, links)
│   ├── models.py         Document, Chunk, ChatRequest, ChatResponse
│   ├── phase1_loading/   ├── phase2_chunking/   ├── phase3_embedding/
│   ├── phase4_retrieval/ ├── phase5_generation/ (guardrails, prompts, generator)
│   └── api/main.py       FastAPI app
├── app.py                Vercel / uvicorn entry point (exposes `app`)
├── public/               chat UI: index.html, styles.css, app.js
├── scripts/              ingest, ask, check_groq, inspect_*, eval_retrieval
├── tests/                unit, retrieval, end-to-end
├── storage/              raw/ (gitignored), processed/ + chroma/ (committed index)
├── SOURCES.md            source list (15 official URLs, with ingestion status)
├── sources.csv           same source list, machine-readable
├── SAMPLE_QA.md          10 sample questions and answers from the live site
└── DISCLAIMER.md         disclaimer snippet used in the UI
```
