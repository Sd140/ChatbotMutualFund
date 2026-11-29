# Architecture: HDFC Mutual Fund FAQ Assistant (Groww)

Based on [PRD.md](./PRD.md). This document describes how the system is built: components, data flow, the RAG stages as separate implementation phases, guardrails, and project layout.

---

## 1. System Overview

The system has two pipelines that share a vector store:

1. **Ingestion pipeline (offline, run on demand):** Loading → Chunking → Embedding. Turns the 5 Groww pages into vectors in ChromaDB.
2. **Query pipeline (online, per question):** Guardrails → Retrieval → Generation → Response. Answers a user question from the stored vectors.

```
                         INGESTION PIPELINE (offline: `python scripts/ingest.py`)
  ┌──────────────┐     ┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
  │ 5 Groww URLs │────▶│ Phase 1: LOADING │────▶│ Phase 2: CHUNKING│────▶│ Phase 3:EMBEDDING│
  │ (config.py)  │     │ fetch + clean    │     │ section-aware    │     │ all-MiniLM-L6-v2 │
  └──────────────┘     │ → documents.jsonl│     │ → chunks.jsonl   │     │ → ChromaDB       │
                       └──────────────────┘     └──────────────────┘     └────────┬─────────┘
                                                                                  │
                                                                         ┌────────▼─────────┐
                                                                         │    ChromaDB      │
                                                                         │ (storage/chroma) │
                                                                         └────────▲─────────┘
                         QUERY PIPELINE (online: FastAPI)                         │
  ┌──────────┐  POST   ┌──────────────────┐     ┌──────────────────┐     ┌────────┴─────────┐
  │ Chat UI  │────────▶│ Input guardrails │────▶│ Phase 4:RETRIEVAL│────▶│Phase 5:GENERATION│
  │ (browser)│ /api/   │ PII → intent     │     │ embed query,     │     │ Groq LLM +       │
  │          │  chat   │ (may short-      │     │ top-k + filters  │     │ output validation│
  │          │◀────────│  circuit)        │     └──────────────────┘     └────────┬─────────┘
  └──────────┘  JSON   └──────────────────┘                                       │
        ▲                                                                         │
        └──────────────────── answer + 1 source link + "Last updated" ◀───────────┘
```

## 2. Tech Stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ | |
| Loading | `requests` + `beautifulsoup4` | Fallback: `playwright` if the pages turn out to be JS-rendered (verify in Phase 1). |
| Embedding model | `all-MiniLM-L6-v2`, ONNX export run by ChromaDB (`ONNXMiniLM_L6_V2`, ONNX Runtime, CPU) | 384-dim vectors, L2-normalized, 256-token truncation. PyTorch / `sentence-transformers` is not used (it made the deploy bundle 5.77 GB). |
| Vector DB | ChromaDB (persistent, local) | Cosine distance (`hnsw:space = cosine`). |
| LLM | Groq API, model `qwen/qwen3.8-27b` | Model ID to be confirmed (PRD open question 4). |
| Backend API | FastAPI + Uvicorn | Serves `/api/*` and the static frontend locally; on Vercel, a serverless function (§16). |
| Frontend | HTML + CSS + vanilla JS | Single page, no build step. |
| Config / secrets | `python-dotenv`, `.env` | `GROQ_API_KEY` lives only in `.env` (gitignored) locally, and in Vercel environment variables when deployed. |
| Dependencies | `pyproject.toml` + `uv.lock`; `requirements.txt` / `requirements-dev.txt` | Runtime deps only in the main list (chromadb, groq, fastapi, pydantic, python-dotenv); ingestion, uvicorn and pytest are dev-only. |

## 3. Project Layout

```
RAG bot groww/
├── data/
│   ├── PRD.md
│   └── architecture.md
├── src/
│   ├── config.py                 # URLs, scheme aliases, model names, paths, k, thresholds
│   ├── models.py                 # Document, Chunk, ChatRequest, ChatResponse (pydantic)
│   ├── phase1_loading/
│   │   └── loader.py             # fetch + clean the 5 URLs → documents.jsonl
│   ├── phase2_chunking/
│   │   └── chunker.py            # documents.jsonl → chunks.jsonl
│   ├── phase3_embedding/
│   │   └── embedder.py           # chunks.jsonl → vectors in ChromaDB
│   ├── phase4_retrieval/
│   │   └── retriever.py          # query → top-k chunks
│   ├── phase5_generation/
│   │   ├── guardrails.py         # PII detection, intent classification, output validation
│   │   ├── prompts.py            # system prompt + refusal / no-info templates
│   │   └── generator.py          # Groq call, answer assembly
│   └── api/
│       └── main.py               # FastAPI app: /api/chat, /api/meta, static files
├── public/
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── scripts/
│   └── ingest.py                 # runs Phase 1 → 2 → 3 (each also runnable alone)
├── storage/                      # generated; raw/ gitignored, processed/ + chroma/ committed (the index)
│   ├── raw/                      # raw HTML per URL
│   ├── processed/                # documents.jsonl, chunks.jsonl
│   └── chroma/                   # ChromaDB persistence
├── tests/
├── api/index.py                  # Vercel serverless entry (exposes the FastAPI app)
├── app.py                        # same app for `uvicorn app:app`
├── vercel.json
├── .env.example
├── pyproject.toml, uv.lock       # runtime deps + dev group (Vercel installs with uv)
└── requirements.txt, requirements-dev.txt
```

Each phase reads the previous phase's output file and writes its own. This keeps every stage visible, independently runnable, and easy to demo (`python -m src.phase2_chunking.chunker` re-chunks without re-fetching).

## 4. Data Contracts

```python
class Document:                 # output of Phase 1
    doc_id: str                 # e.g. "hdfc-large-cap-fund-direct-growth"
    url: str                    # one of the 5 corpus URLs
    scheme: str | None          # "HDFC Large Cap Fund" (None for AMC page)
    page_type: str              # "amc" | "scheme"
    title: str
    sections: list[Section]     # [{heading: str, text: str}] in page order
    fetched_at: str             # ISO date, drives "Last updated from sources"

class Chunk:                    # output of Phase 2
    chunk_id: str               # f"{doc_id}::{section_slug}::{n}"
    text: str                   # prefixed with scheme + section, see 6.2
    metadata: {url, scheme, page_type, section, fetched_at, chunk_index}

class ChatResponse:             # API output
    type: "answer" | "refusal" | "performance" | "pii_blocked" | "no_info" | "clarify"
                                # clarify: question needs a scheme name (added in Phase 6)
    answer: str                 # ≤ 3 sentences
    source_url: str | None      # exactly one link (None only for pii_blocked)
    last_updated: str | None    # "Last updated from sources: <date>"
```

## 5. Phase 1 — Loading

**Input:** the 5 URLs in `config.CORPUS` (each with `doc_id`, `scheme`, `page_type`).
**Output:** `storage/raw/<doc_id>.html`, `storage/processed/documents.jsonl`.

Steps:
1. **Allow-list fetch.** Iterate over `config.CORPUS` only. No link discovery, no following of `<a href>`; this enforces the PRD crawl rule by construction.
2. **Polite fetching.** Browser-like User-Agent with no personal details, a 1–2 s delay between requests, a timeout and 2 retries. Check `robots.txt` once before fetching.
3. **Cache raw HTML** so later phases can be re-run without hitting the network.
4. **Extract content.**
   - Remove `script`, `style`, `nav`, `footer`, header, and cookie / login banners.
   - Groww is built on Next.js, so pages may embed structured data in a `<script id="__NEXT_DATA__">` JSON block. If present, read fund facts (expense ratio, exit load, min SIP, benchmark, riskometer, lock-in) from it. It is more reliable than scraping visible text.
   - Otherwise, walk visible headings and keep `{heading, text}` sections, plus key–value rows from fact tables (e.g. "Expense ratio: 0.xx%").
5. **Record `fetched_at`** (the fetch date) on every document.

**Phase 1 exit check:** print each document's sections and confirm the key facts (expense ratio, exit load, min SIP, benchmark, riskometer; lock-in for ELSS) were captured for all 4 schemes. If they are missing, the page is JS-rendered, so switch the fetcher to Playwright.

## 6. Phase 2 — Chunking

**Input:** `documents.jsonl`. **Output:** `chunks.jsonl`.

### 6.1 Strategy: section-aware chunking with fact chunks

The PRD leaves chunking to the implementer. Chosen approach:

| Content | How it is chunked |
|---|---|
| **Key facts** (expense ratio, exit load, min SIP / lump sum, lock-in, riskometer, benchmark, fund manager, AUM) | One small **fact chunk** per fact, or a few related facts grouped together. |
| **Prose sections** (fund objective, about the AMC, tax info, how-to text) | Split on section boundaries; sections longer than ~800 characters are split recursively (paragraph → sentence) into ~500-character chunks with ~80 characters of overlap. |

**Rationale:**
- Most PRD questions target a single fact ("Exit load of HDFC Mid Cap?"). Small fact chunks make retrieval precise and stop facts from different schemes mixing in one chunk.
- `all-MiniLM-L6-v2` truncates input at 256 word-pieces and works best on short passages, so chunks stay well under that limit.
- Section boundaries keep each chunk about a single topic, which helps both retrieval and citation.

### 6.2 Contextual prefix

Each chunk's text is prefixed before embedding so that it is self-describing:

```
[HDFC Mid Cap Fund Direct Growth | Exit load]
Exit load of 1% if redeemed within 1 year.
```

Without the prefix, "Exit load of 1%..." looks identical across schemes and the right scheme cannot be retrieved.

## 7. Phase 3 — Embedding

**Input:** `chunks.jsonl`. **Output:** ChromaDB collection `hdfc_mf_faq` in `storage/chroma/`.

1. Load the model once (`lru_cache` singleton): ChromaDB's ONNX export of all-MiniLM-L6-v2, `ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])`. CPU only keeps results deterministic and avoids CoreML/GPU differences between the Mac used for ingestion and Linux on Vercel. Same weights as the sentence-transformers model, with 256-token truncation and L2-normalized 384-dim output. The ~80 MB model is downloaded on first use to `~/.cache/chroma/onnx_models/all-MiniLM-L6-v2`, or to `config.EMBEDDING_CACHE_DIR` in the temp dir on Vercel.
2. Embed chunk texts in batches of 32.
3. **Embeddings are computed explicitly in this phase and passed to Chroma** (`collection.upsert(ids, embeddings, documents, metadatas)`); the collection has no embedding function attached, even though the model comes from Chroma's package. This keeps the Embedding stage visible and swappable.
4. Collection is created with `metadata={"hnsw:space": "cosine"}`.
5. **Re-ingestion is idempotent:** the collection is cleared and rebuilt on each run, so stale chunks never remain.

The same embedder instance (`embedder.embed_query`) is reused in Phase 4 so that query and document vectors always come from the same model.

**Where the store is opened.** Ingestion (`get_collection(reset=True)`) writes `storage/chroma/` directly; that directory is the committed index. Serving (`get_collection()`, i.e. `chroma_path(write=False)`) copies it once into a working copy in the temp dir and opens that, because Chroma/SQLite write to the store even on reads and the deployed filesystem is read-only. As a side effect, local runs and tests never modify the committed index.

## 8. Phase 4 — Retrieval

**Input:** the user question (already passed through the guardrails). **Output:** the top-k chunks with scores.

1. **Scheme detection:** match the question against `config.SCHEME_ALIASES` (e.g. "large cap", "bluechip" → HDFC Large Cap Fund; "flexi", "equity fund" → HDFC Flexi Cap; "elss", "tax saver" → HDFC ELSS; "mid cap" → HDFC Mid Cap).
2. **Query embedding** with the Phase 3 embedder.
3. **Vector search** in ChromaDB, `k = 4`. If exactly one scheme was detected, apply `where={"scheme": <scheme>}` together with the AMC page so that answers don't use another scheme's facts.
4. **Relevance threshold:** if the best cosine similarity is below `config.MIN_SIMILARITY` (start at ~0.35 and tune on test questions), return no chunks. The response then becomes `no_info`.
5. **Ambiguity:** if the question needs a scheme (e.g. "What is the exit load?") but none was detected, the answer asks the user to name one of the 4 schemes instead of guessing.

## 9. Phase 5 — Generation and Guardrails

### 9.1 Request flow

```
question
   │
   ▼
[1] PII check ──── match ───▶ pii_blocked   (nothing logged, nothing sent to the LLM)
   │ clean
   ▼
[2] Intent check ─ advice ──▶ refusal       (template + educational link)
   │             ─ performance ▶ performance (template + factsheet link)
   │ factual
   ▼
[3] Retrieval ──── no chunks ▶ no_info      (template + AMC overview link)
   │ chunks
   ▼
[4] LLM call (Groq) with retrieved context
   │
   ▼
[5] Output validation ─ fails ▶ no_info
   │ passes
   ▼
answer + source_url + "Last updated from sources: <date>"
```

Steps 1–3 are deterministic and cheap. The LLM is called only for in-scope, PII-free factual questions that have supporting context.

### 9.2 PII guard (`guardrails.detect_pii`)

Regex-based and run **before** any logging or LLM call:

| PII | Pattern (indicative) |
|---|---|
| PAN | `[A-Z]{5}[0-9]{4}[A-Z]` (case-insensitive) |
| Aadhaar | 12 digits, optionally grouped `XXXX XXXX XXXX` |
| Phone | `(\+91[\s-]?)?[6-9]\d{9}` |
| Email | standard email regex |
| OTP | 4–8 digit number near the word "otp" / "code" |
| Account number | 9–18 consecutive digits |

On a match the response is: *"For your security, please don't share personal details like PAN, Aadhaar, account numbers, OTPs, email or phone numbers. I can only answer general questions about HDFC mutual fund schemes."* The frontend also runs the same checks before sending, as a first line of defense. The server check remains authoritative.

### 9.3 Intent check (`guardrails.classify_intent`)

Keyword and pattern rules, kept transparent for the demo:

- **advice:** "should I", "buy", "sell", "invest in", "worth it", "better", "best", "recommend", "which fund", "good fund", "safe", "my portfolio" → **refusal**
- **performance:** "return", "returns", "CAGR", "performance", "how much will I earn", "NAV growth", "compare returns" → **performance**
- otherwise → **factual**

As a second layer, the LLM system prompt also instructs the model to refuse advice, so phrasing missed by the rules is still caught.

### 9.4 Prompt (`prompts.py`)

System prompt (summary):
- You answer factual questions about HDFC Mutual Fund schemes using **only** the provided context.
- No investment advice, opinions, recommendations, return calculations, or comparisons.
- At most **3 sentences**. If the context does not contain the answer, say so.
- Return JSON: `{"answer": "...", "source_url": "<one URL taken from the context metadata>"}`.

User message: the question plus numbered context chunks, each tagged with its `url` and `section`.

Groq call settings: `temperature=0`, a bounded `max_tokens`, JSON response format. Qwen3 models may emit `<think>…</think>` reasoning; disable it via Groq's reasoning options where supported, and in any case strip it before parsing.

### 9.5 Output validation (`guardrails.validate_output`)

- The JSON parses, and `answer` is non-empty.
- `source_url` is one of the 5 corpus URLs **and** belongs to a retrieved chunk; otherwise fall back to the top chunk's URL.
- Sentence count ≤ 3; otherwise truncate to the first 3 sentences.
- Reject the answer if it contains advice phrasing or numeric return claims (e.g. "% returns", "CAGR").
- Append `Last updated from sources: <fetched_at>` from the cited chunk's metadata.

### 9.6 Fixed links for templated responses

Defined in `config.py`. The values depend on PRD open questions 2 and 3:

| Constant | Used for | Default until decided |
|---|---|---|
| `EDUCATION_URL` | refusal responses | AMC overview page (corpus URL #1) |
| `FACTSHEET_URLS[scheme]` | performance responses | that scheme's Groww page |
| `FALLBACK_URL` | no_info responses | AMC overview page |

## 10. API

| Method | Path | Body / Response |
|---|---|---|
| `POST` | `/api/chat` | `{ "question": str }` → `ChatResponse` |
| `GET` | `/api/meta` | `{ "examples": [3 strings], "last_updated": str, "disclaimer": str }` |
| `GET` | `/` | serves `public/index.html` |

- Input limits: question length ≤ 500 characters; empty input is rejected.
- Stateless: no conversation history is stored server-side, and no PII-bearing input is logged.

## 11. Frontend

Single-page chat in the style of Claude / ChatGPT, with styling suitable for Groww:

```
┌─────────────────────────────────────────────────────────┐
│  [logo]  HDFC Mutual Fund FAQ          Facts-only badge  │  ← header
├─────────────────────────────────────────────────────────┤
│                                                         │
│   Hi! Ask me facts about HDFC Mutual Fund schemes.      │  ← empty state:
│   ┌───────────────────┐ ┌───────────────┐ ┌───────────┐ │    welcome line +
│   │Expense ratio of   │ │ ELSS lock-in  │ │ Min SIP   │ │    3 example chips
│   │HDFC Large Cap?    │ │ period?       │ │ Mid Cap?  │ │
│   └───────────────────┘ └───────────────┘ └───────────┘ │
│        Facts-only. No investment advice.                │
│                                                         │
│   (after first question: message bubbles, newest last;  │
│    each answer shows a "Source" link + "Last updated")  │
├─────────────────────────────────────────────────────────┤
│  [ Ask about expense ratio, exit load, SIP...    ] [➤]  │  ← fixed input bar
│  Facts-only. No investment advice. Not a recommendation.│  ← persistent disclaimer
└─────────────────────────────────────────────────────────┘
```

- Clicking an example chip sends it as a question.
- Answer bubble: answer text, a source link rendered as a chip (opens in a new tab), and a muted "Last updated from sources: <date>" line.
- Refusal and PII responses are styled distinctly (neutral info style, not error red).
- Loading indicator while waiting; Enter sends, Shift+Enter adds a newline; responsive down to mobile width.
- Clean, minimal visual design (white background, single green accent, rounded cards, system font). No Groww logo or trademarks are used; it is styled "for" Groww, not as Groww.

## 12. Configuration

`config.py` holds everything tunable in one place: `CORPUS` (5 URLs plus metadata), `SCHEME_ALIASES`, `EMBEDDING_MODEL` (a label: `"all-MiniLM-L6-v2 (ONNX, via ChromaDB)"`), `EMBEDDING_CACHE_DIR` (temp-dir model cache on Vercel, `None` locally), `LLM_MODEL = "qwen/qwen3.8-27b"`, `TOP_K = 4`, `MIN_SIMILARITY`, chunk size and overlap, storage paths, fixed links (9.6), and the UI example questions.

`.env`: `GROQ_API_KEY=...` (`.env.example` is committed with a blank value).

## 13. Implementation Phases

| Phase | Deliverable | Done when |
|---|---|---|
| 0 | Project skeleton, `config.py`, `requirements.txt`, `.env.example` | `pip install -r requirements-dev.txt` succeeds |
| 1 | Loading | `documents.jsonl` has 5 docs with all key facts for the 4 schemes |
| 2 | Chunking | `chunks.jsonl` produced; fact chunks are visible per scheme |
| 3 | Embedding | ChromaDB collection populated; count matches chunk count |
| 4 | Retrieval | For a test set of ~15 questions, the correct chunk appears in the top-4 |
| 5 | Generation + guardrails | All PRD acceptance criteria pass on the test set |
| 6 | API + UI | End-to-end demo in the browser |

## 14. Testing

- **Unit:** PII regexes (positive and negative cases), intent rules, sentence truncation, URL validation.
- **Retrieval eval:** a small `tests/eval_questions.json` (question → expected scheme, section and URL) used to measure top-k hit rate and tune `MIN_SIMILARITY`.
- **End-to-end:** one question per PRD example, plus advice, performance, PII and out-of-scope cases. Assert the response type, ≤ 3 sentences, exactly one corpus URL, and the presence of "Last updated".

## 15. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Pages are JS-rendered, so `requests` gets no facts | Read `__NEXT_DATA__` JSON; fall back to Playwright (Phase 1 exit check). |
| Facts from different schemes get mixed | Fact chunks, contextual prefix, scheme metadata filter. |
| LLM hallucinates or cites the wrong link | `temperature=0`, context-only prompt, JSON output, server-side URL validation. |
| Statement-download info is not on the 5 pages | `no_info` response with the fallback link until PRD open question 1 is resolved. |
| Groq model ID differs from the PRD | Model name lives in `config.py`; verify before Phase 5. |
| Data goes stale | `fetched_at` shown on every answer; re-run `scripts/ingest.py` to refresh. |

## 16. Deployment (Vercel)

- **Entry point:** `api/index.py` exposes the FastAPI `app` as a Python serverless function. `vercel.json` rewrites `/api/*` and `/health` to it, sets a 60 s max duration, and bundles `src/**`, `storage/chroma/**` and `storage/processed/documents.jsonl` with the function.
- **Frontend:** `public/` (`index.html`, `styles.css`, `app.js`) is served from Vercel's CDN at `/`, not by the function.
- **Read-only filesystem** (`VERCEL=1` sets `config.IS_SERVERLESS`): on cold start the committed index is copied to the temp dir and opened there (§7), and the ONNX model is downloaded to the temp dir (`config.EMBEDDING_CACHE_DIR`). The model download (~80 MB) happens on a new container's first question and slows that request.
- **Secrets:** `GROQ_API_KEY` is set in the Vercel project's environment variables; `.env` is not deployed.
- **500 MB function limit:** Vercel installs with uv from `pyproject.toml` / `uv.lock` (runtime deps only). The bundle fits because (1) embeddings use ONNX Runtime instead of PyTorch, which had made the bundle 5.77 GB, (2) ingestion, server and test packages are in the dev group, and (3) `[tool.uv] exclude-dependencies = ["kubernetes"]` drops chromadb's unused `kubernetes` package (~119 MB). Estimated Linux bundle: ~338 MB. `.vercelignore` also keeps tests, scripts, docs and raw pages out.
