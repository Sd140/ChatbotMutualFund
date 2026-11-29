# Implementation Plan: HDFC Mutual Fund FAQ Assistant (Groww)

Phase-wise build plan based on [architecture.md](./architecture.md) and [PRD.md](./PRD.md).

**How to use this document:** implement one phase at a time. Each phase lists its goal, the files it touches, step-by-step tasks, the commands to run, and **exit criteria**. Do not start the next phase until the current phase's exit criteria pass.

---

Progress Tracker

| Phase | Name                    | Main output                            | Status |
| ----- | ----------------------- | -------------------------------------- | ------ |
| 0     | Project setup           | Skeleton, config, deps, Groq check     | ✅     |
| 1     | Loading                 | `storage/processed/documents.jsonl`  | ✅     |
| 2     | Chunking                | `storage/processed/chunks.jsonl`     | ✅     |
| 3     | Embedding               | ChromaDB collection `hdfc_mf_faq`    | ✅     |
| 4     | Retrieval               | `retrieve(question)` + eval hit rate | ✅     |
| 5     | Generation + guardrails | `answer(question) → ChatResponse`   | ✅     |
| 6     | API + UI                | Working chat in the browser            | ✅     |
| 7     | Testing + polish        | Test suite green, README, demo script  | ✅     |

Dependency chain: `0 → 1 → 2 → 3 → 4 → 5 → 6 → 7`. Phase 5's PII and intent guardrails (5A) do not depend on retrieval and can be built in parallel with Phases 1–4 if desired.

---

## Phase 0 — Project Setup

**Goal:** a runnable project skeleton with configuration, dependencies, secrets handling, and a confirmed Groq model ID.

### Files

```
src/__init__.py
src/config.py
src/models.py
src/phase1_loading/__init__.py   (and an empty __init__.py in every phase/api package)
scripts/check_groq.py
requirements.txt
.env.example
.gitignore
```

### Tasks

1. **Create the folder structure** from architecture.md §3, including `storage/raw`, `storage/processed`, `storage/chroma`, `tests/`, and `public/`.
2. **`requirements.txt`:**
   ```
   requests
   beautifulsoup4
   lxml
   sentence-transformers
   chromadb
   groq
   fastapi
   uvicorn[standard]
   python-dotenv
   pydantic
   pytest
   ```

   Pin exact versions after the first successful install (`pip freeze`). Add `playwright` only if Phase 1 shows the pages need it.

   > **Updated (Vercel deploy):** `sentence-transformers` was dropped (it pulled in PyTorch and made the deploy bundle 5.77 GB against Vercel's 500 MB limit); embeddings now use ChromaDB's bundled ONNX model (see Phase 3). Dependencies are split: `requirements.txt` holds runtime deps only (`chromadb`, `groq`, `fastapi`, `pydantic`, `python-dotenv`); `requirements-dev.txt` is `-r requirements.txt` plus `requests`, `beautifulsoup4`, `lxml`, `uvicorn[standard]`, `pytest`. The same split lives in `pyproject.toml` (runtime deps + a `dev` group) with `uv.lock`; Vercel installs from those with uv, and `[tool.uv] exclude-dependencies = ["kubernetes"]` drops chromadb's unused `kubernetes` package. Local install: `pip install -r requirements-dev.txt` or `uv sync`.
3. **Virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements-dev.txt   # updated: was requirements.txt before the runtime/dev split
   ```
4. **`.env.example`** containing `GROQ_API_KEY=`. Copy it to `.env` and fill in the key from https://console.groq.com/keys.
5. **`.gitignore`:** `.venv/`, `.env`, `storage/`, `__pycache__/`, `.pytest_cache/`.
6. **`src/config.py`**, holding every tunable value:
   ```python
   from pathlib import Path
   import os
   from dotenv import load_dotenv

   load_dotenv()
   ROOT = Path(__file__).resolve().parent.parent

   # Corpus: the ONLY pages that may be fetched
   CORPUS = [
       {"doc_id": "hdfc-amc", "page_type": "amc", "scheme": "HDFC Mutual Fund",
        "url": "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"},
       {"doc_id": "hdfc-large-cap", "page_type": "scheme", "scheme": "HDFC Large Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"},
       {"doc_id": "hdfc-flexi-cap", "page_type": "scheme", "scheme": "HDFC Flexi Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth"},
       {"doc_id": "hdfc-elss", "page_type": "scheme", "scheme": "HDFC ELSS Tax Saver Fund",
        "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth"},
       {"doc_id": "hdfc-mid-cap", "page_type": "scheme", "scheme": "HDFC Mid Cap Fund",
        "url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"},
   ]
   CORPUS_URLS = {d["url"] for d in CORPUS}

   SCHEME_ALIASES = {
       "HDFC Large Cap Fund": ["large cap", "largecap", "bluechip", "top 100"],
       "HDFC Flexi Cap Fund": ["flexi cap", "flexicap", "flexi", "equity fund"],
       "HDFC ELSS Tax Saver Fund": ["elss", "tax saver", "taxsaver", "tax saving"],
       "HDFC Mid Cap Fund": ["mid cap", "midcap", "mid-cap"],
   }

   # Models
   EMBEDDING_MODEL = "all-MiniLM-L6-v2 (ONNX, via ChromaDB)"   # label only; see Phase 3
   LLM_MODEL = "qwen/qwen3.8-27b"          # confirm with scripts/check_groq.py
   GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

   # Chunking
   CHUNK_SIZE = 500
   CHUNK_OVERLAP = 80
   SECTION_SPLIT_THRESHOLD = 800

   # Retrieval
   COLLECTION_NAME = "hdfc_mf_faq"
   TOP_K = 4
   MIN_SIMILARITY = 0.35                   # tune in Phase 4

   # Paths
   RAW_DIR = ROOT / "storage" / "raw"
   PROCESSED_DIR = ROOT / "storage" / "processed"
   CHROMA_DIR = ROOT / "storage" / "chroma"
   DOCUMENTS_FILE = PROCESSED_DIR / "documents.jsonl"
   CHUNKS_FILE = PROCESSED_DIR / "chunks.jsonl"

   # Fixed links (PRD open questions 2 & 3; defaults until decided)
   AMC_URL = CORPUS[0]["url"]
   EDUCATION_URL = AMC_URL
   FALLBACK_URL = AMC_URL
   FACTSHEET_URLS = {d["scheme"]: d["url"] for d in CORPUS if d["page_type"] == "scheme"}

   # UI
   EXAMPLE_QUESTIONS = [
       "What is the expense ratio of HDFC Large Cap Fund?",
       "What is the lock-in period of HDFC ELSS Tax Saver Fund?",
       "What is the minimum SIP amount for HDFC Mid Cap Fund?",
   ]
   DISCLAIMER = "Facts-only. No investment advice."
   MAX_QUESTION_LENGTH = 500
   ```
7. **`src/models.py`:** pydantic models `Section`, `Document`, `Chunk`, `ChatRequest`, `ChatResponse`, matching architecture.md §4. `ChatResponse.type` is a `Literal["answer", "refusal", "performance", "pii_blocked", "no_info"]`.
8. **`scripts/check_groq.py`:** lists the Groq models available to your key and checks that `config.LLM_MODEL` is among them:
   ```python
   from groq import Groq
   from src import config

   ids = [m.id for m in Groq(api_key=config.GROQ_API_KEY).models.list().data]
   print("\n".join(sorted(ids)))
   print("\nConfigured model available:", config.LLM_MODEL in ids)
   ```

### Run

```bash
python -m scripts.check_groq
```

### Exit criteria

- [ ] `pip install -r requirements-dev.txt` succeeds inside `.venv`.
- [ ] `python -c "from src import config, models"` runs without errors.
- [ ] `check_groq.py` prints `True`. If it prints `False`, choose the closest Qwen model from the list, update `LLM_MODEL`, and note the change in PRD open question 4.

---

## Phase 1 — Loading

**Goal:** fetch the 5 corpus pages (and nothing else) and turn them into clean, structured `Document` records.

### Files

```
src/phase1_loading/loader.py
scripts/inspect_documents.py
```

### Tasks

1. **Spike first: check how the pages render.** Fetch one scheme page with `requests` and check whether the facts are in the raw HTML:

   ```bash
   python -c "import requests; h=requests.get('https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth', headers={'User-Agent':'Mozilla/5.0'}, timeout=20).text; print(len(h), '__NEXT_DATA__' in h, 'xpense' in h, 'xit load' in h)"
   ```

   - `__NEXT_DATA__` is present → **Path A:** parse the embedded JSON (preferred).
   - No JSON, but the facts appear in the HTML → **Path B:** parse the visible HTML.
   - Neither → **Path C:** add `playwright`, render the page, then use Path B on the rendered HTML.

   Record which path was chosen at the top of `loader.py`.
2. **`robots.txt` check:** use `urllib.robotparser` to confirm each URL may be fetched. Log and skip any URL that is disallowed.
3. **`fetch(url) -> str`:**

   - Generic browser User-Agent (no personal details), 20 s timeout, 2 retries with backoff, `time.sleep(1.5)` between URLs.
   - Save to `RAW_DIR / f"{doc_id}.html"`.
   - `--use-cache` flag: read from `RAW_DIR` instead of the network when the file exists.
4. **`extract(html, corpus_entry) -> Document`:**

   - **Path A:** `json.loads(soup.find("script", id="__NEXT_DATA__").string)`. Explore the structure once (dump it to `storage/raw/<doc_id>.json`), then write a small mapping that pulls out: expense ratio, exit load, min SIP, min lump sum, lock-in, riskometer / risk level, benchmark, fund manager(s), AUM, fund objective / description, plus any FAQ or tax text. Turn each into a `Section(heading=..., text=...)`.
   - **Path B:** remove `script`, `style`, `nav`, `header`, `footer`, `noscript` and banners; walk `h1`–`h4` and collect the text under each heading as a section; turn fact tables / label–value pairs into `"Label: value"` lines.
   - Normalize whitespace, drop empty sections and de-duplicate repeated text.
   - Set `fetched_at = date.today().isoformat()`.
   - **Never follow links:** the loader iterates only over `config.CORPUS`.
5. **`run() -> list[Document]`:** loops over `CORPUS`, writes `DOCUMENTS_FILE` as JSONL (one `Document` per line), and prints a summary.
6. **`scripts/inspect_documents.py`:** prints each document's title, number of sections, and section headings, then a **fact checklist** per scheme:

   ```
   HDFC Mid Cap Fund   expense_ratio ✔  exit_load ✔  min_sip ✔  benchmark ✔  riskometer ✔
   HDFC ELSS Tax Saver expense_ratio ✔  exit_load ✔  min_sip ✔  benchmark ✔  riskometer ✔  lock_in ✔
   ```

   (A simple keyword search over each document's sections is enough.)

### Run

```bash
python -m src.phase1_loading.loader          # live fetch
python -m src.phase1_loading.loader --use-cache
python -m scripts.inspect_documents
```

### Exit criteria

- [ ] `documents.jsonl` has exactly **5** lines, one per corpus URL.
- [ ] The fact checklist shows ✔ for expense ratio, exit load, min SIP, benchmark and riskometer for all 4 schemes, and lock-in for ELSS.
- [ ] The network log shows only the 5 corpus URLs (plus `robots.txt`) were requested.
- [ ] Manually compare 3 facts against the live pages in a browser; they match.
- [ ] Note in `loader.py` whether statement-download instructions appear on any page (input to PRD open question 1).

---

## Phase 2 — Chunking

**Goal:** turn documents into small, self-describing chunks: fact chunks for key facts and section chunks for prose.

### Files

```
src/phase2_chunking/chunker.py
scripts/inspect_chunks.py
```

### Tasks

1. **Classify sections:** a section is a **fact section** if its heading or text matches a key-fact label (expense ratio, exit load, minimum SIP, minimum lump sum, lock-in, riskometer / risk, benchmark, fund manager, AUM, NAV date). Everything else is **prose**.
2. **Fact chunks:** one chunk per fact section; very short related facts on the same page (e.g. min SIP + min lump sum) may be merged into one chunk.
3. **Prose chunks:**
   - If the section is ≤ `SECTION_SPLIT_THRESHOLD` characters, it becomes one chunk.
   - Otherwise split recursively by paragraph (`\n\n`), then sentence (`(?<=[.!?])\s+`), packing pieces up to `CHUNK_SIZE` characters with `CHUNK_OVERLAP` characters of overlap.
4. **Contextual prefix** on every chunk (architecture.md §6.2):
   ```python
   text = f"[{doc.title or doc.scheme} | {section.heading}]\n{body}"
   ```
5. **Metadata:** `url`, `scheme`, `page_type`, `section`, `fetched_at`, `chunk_index`, `chunk_type` (`fact` / `prose`). ChromaDB metadata values must be `str` / `int` / `float` / `bool`; **never `None`**. Use `"HDFC Mutual Fund"` as the scheme for the AMC page.
6. **IDs:** `chunk_id = f"{doc_id}::{slugify(section.heading)}::{n}"`. They must be unique and stable across runs.
7. **`run()`:** read `DOCUMENTS_FILE` and write `CHUNKS_FILE` (JSONL).
8. **`scripts/inspect_chunks.py`:** prints the total number of chunks, counts by scheme and by `chunk_type`, the max / mean chunk length, and all fact chunks for one chosen scheme.
9. **Unit tests** in `tests/test_chunker.py`: the splitter respects `CHUNK_SIZE`, the overlap is present, the prefix is present, IDs are unique, and there are no `None` metadata values.

### Run

```bash
python -m src.phase2_chunking.chunker
python -m scripts.inspect_chunks
pytest tests/test_chunker.py
```

### Exit criteria

- [ ] Every chunk is ≤ ~1,000 characters including the prefix (comfortably under MiniLM's 256-token limit).
- [ ] Each of the 4 schemes has fact chunks for expense ratio, exit load, min SIP, benchmark and riskometer (and lock-in for ELSS).
- [ ] No chunk mixes facts from two schemes.
- [ ] All chunk IDs are unique; `pytest tests/test_chunker.py` passes.

---

## Phase 3 — Embedding

**Goal:** embed every chunk with `all-MiniLM-L6-v2` and store it in a persistent ChromaDB collection.

### Files

```
src/phase3_embedding/embedder.py
```

### Tasks

1. **Embedder wrapper** (a singleton, reused by Phase 4).

   > **Updated:** originally `sentence-transformers` (PyTorch). Replaced with ChromaDB's ONNX export of the same model so the Vercel bundle fits under 500 MB. Same weights, 256-token truncation, L2-normalised 384-dim vectors; retrieval results were unchanged (smoke-query similarities 0.885 / 0.848 / 0.730, eval 21/21).

   ```python
   from functools import lru_cache
   from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
   from src import config

   BATCH_SIZE = 32

   @lru_cache(maxsize=1)
   def get_model() -> ONNXMiniLM_L6_V2:
       # CPU provider only, so Mac (ingest) and Linux (Vercel) give the same vectors.
       model = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
       if config.EMBEDDING_CACHE_DIR is not None:   # Vercel: only the temp dir is writable
           model.DOWNLOAD_PATH = config.EMBEDDING_CACHE_DIR
       return model

   def embed_texts(texts: list[str]) -> list[list[float]]:
       model = get_model()
       vectors = []
       for start in range(0, len(texts), BATCH_SIZE):
           vectors.extend(v.tolist() for v in model(texts[start:start + BATCH_SIZE]))
       return vectors

   def embed_query(text: str) -> list[float]:
       return get_model()([text])[0].tolist()
   ```
2. **Chroma client helper:**
   ```python
   import chromadb

   def get_collection(reset: bool = False):
       client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
       if reset:
           try:
               client.delete_collection(config.COLLECTION_NAME)
           except Exception:
               pass
       return client.get_or_create_collection(
           config.COLLECTION_NAME, metadata={"hnsw:space": "cosine"})
   ```

   > **Updated:** the client now opens `chroma_path(write=reset)`. Ingestion (`reset=True`) writes `storage/chroma` (the committed index); serving opens a working copy in the temp dir, because Chroma/SQLite write even on reads and Vercel's filesystem is read-only. Local runs and tests therefore never modify the committed index.
3. **`run()`:**
   - Load `CHUNKS_FILE`.
   - `embed_texts([c.text for c in chunks])`: embeddings are computed **here** and passed to Chroma; the collection has no embedding function attached.
   - `collection = get_collection(reset=True)`; `collection.upsert(ids=..., embeddings=..., documents=..., metadatas=...)`.
   - Print: number of chunks embedded, vector dimension (expect **384**), collection count.
4. **Smoke query** at the end of `run()`: embed "exit load of HDFC Mid Cap Fund", query the top 3, and print the section, scheme and similarity (`1 - distance`).

### Run

```bash
python -m src.phase3_embedding.embedder
```

The first run downloads the ONNX model (~80 MB) to `~/.cache/chroma/onnx_models/all-MiniLM-L6-v2` (on Vercel, to the temp dir via `config.EMBEDDING_CACHE_DIR`).

### Exit criteria

- [ ] Vector dimension printed is 384.
- [ ] `collection.count()` equals the number of lines in `chunks.jsonl`.
- [ ] Re-running produces the same count (idempotent; no duplicates).
- [ ] The smoke query's top result is the HDFC Mid Cap exit-load chunk.

---

## Phase 4 — Retrieval

**Goal:** given a question, return the most relevant chunks for the right scheme, or nothing if the question is out of scope.

### Files

```
src/phase4_retrieval/retriever.py
tests/eval_questions.json
scripts/eval_retrieval.py
```

### Tasks

1. **`detect_schemes(question) -> list[str]`:** a lowercase substring match against `SCHEME_ALIASES`. Returns 0, 1 or more schemes.
2. **`retrieve(question) -> RetrievalResult`:**
   ```python
   @dataclass
   class RetrievedChunk:
       text: str
       metadata: dict
       similarity: float

   @dataclass
   class RetrievalResult:
       chunks: list[RetrievedChunk]
       schemes: list[str]
       needs_scheme: bool        # question needs a scheme but none was detected
   ```

   - `q_vec = embed_query(question)`
   - If exactly one scheme was detected:
     `where = {"$or": [{"scheme": s}, {"page_type": "amc"}]}`. Otherwise no filter.
   - `collection.query(query_embeddings=[q_vec], n_results=TOP_K, where=where, include=["documents", "metadatas", "distances"])`
   - `similarity = 1 - distance`; drop chunks below `MIN_SIMILARITY`.
3. **`needs_scheme` rule:** the question mentions a scheme-specific fact (expense ratio, exit load, SIP, NAV, benchmark, riskometer, fund manager, AUM) **and** no scheme was detected **and** it is not an ELSS lock-in question (ELSS lock-in is a general fact). Phase 5 then asks the user which scheme they mean.
4. **Eval set `tests/eval_questions.json`** (~15–20 items):
   ```json
   [
     {"q": "What is the expense ratio of HDFC Large Cap Fund?", "scheme": "HDFC Large Cap Fund", "section_contains": "expense"},
     {"q": "Exit load for HDFC Mid Cap?", "scheme": "HDFC Mid Cap Fund", "section_contains": "exit"},
     {"q": "ELSS lock-in period?", "scheme": "HDFC ELSS Tax Saver Fund", "section_contains": "lock"},
     {"q": "Minimum SIP for flexi cap fund", "scheme": "HDFC Flexi Cap Fund", "section_contains": "sip"},
     {"q": "Benchmark of HDFC Mid Cap Fund", "scheme": "HDFC Mid Cap Fund", "section_contains": "benchmark"},
     {"q": "Riskometer of HDFC ELSS", "scheme": "HDFC ELSS Tax Saver Fund", "section_contains": "risk"},
     {"q": "What is the capital of France?", "expect_empty": true}
   ]
   ```

   Cover every fact type × at least 2 schemes, plus 2–3 out-of-scope questions.
5. **`scripts/eval_retrieval.py`:** for each item, check that a top-k chunk matches the expected scheme and section (or that the result is empty for out-of-scope items). Print the hit rate, each miss with its top-3 results, and the similarity distribution for in-scope vs out-of-scope questions.
6. **Tune `MIN_SIMILARITY`:** choose a value between the lowest in-scope top-1 similarity and the highest out-of-scope top-1 similarity, then update `config.py`.

### Run

```bash
python -m scripts.eval_retrieval
```

### Exit criteria

- [ ] Top-4 hit rate ≥ 90% on in-scope questions.
- [ ] Out-of-scope questions return no chunks.
- [ ] "What is the exit load?" (no scheme) gives `needs_scheme = True`.
- [ ] Every retrieved chunk for a single-scheme question comes from that scheme or the AMC page.

---

## Phase 5 — Generation and Guardrails

**Goal:** a single `answer(question) -> ChatResponse` that applies every PRD rule: PII block, advice refusal, performance redirect, grounded ≤ 3-sentence answers, one citation, and "Last updated".

Built in three parts: **5A** input guardrails, **5B** LLM generation, **5C** output validation and orchestration.

### Files

```
src/phase5_generation/guardrails.py
src/phase5_generation/prompts.py
src/phase5_generation/generator.py
tests/test_guardrails.py
scripts/ask.py
```

### 5A — Input guardrails (`guardrails.py`)

1. **`detect_pii(text) -> list[str]`** returns the PII types found, using the patterns in architecture.md §9.2:
   ```python
   PII_PATTERNS = {
       "PAN": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",                       # re.IGNORECASE
       "Aadhaar": r"\b\d{4}\s?\d{4}\s?\d{4}\b",
       "Phone": r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b",
       "Email": r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b",
       "OTP": r"\b(?:otp|code|pin)\b\D{0,10}\b\d{4,8}\b",         # re.IGNORECASE
       "Account number": r"\b\d{9,18}\b",
   }
   ```

   Make sure ordinary questions don't trigger false positives ("₹500 SIP", "1 year", "3 years lock-in", "0.75%").
2. **`classify_intent(text) -> "advice" | "performance" | "factual"`** using the keyword rules in architecture.md §9.3. Check `performance` before `advice` (so "compare returns" goes to the factsheet link). Use word-boundary regexes so that, for example, "sell" doesn't match inside another word.
3. **`tests/test_guardrails.py`:**
   - PII positives: `ABCDE1234F`, `1234 5678 9012`, `9876543210`, `+91 98765 43210`, `a@b.com`, `my otp is 482913`, `account 123456789012`.
   - PII negatives: `minimum SIP is 100`, `exit load 1% within 1 year`, `lock-in of 3 years`, `expense ratio 0.77%`.
   - Intent: "Should I buy HDFC Mid Cap?" → advice; "Which is the best HDFC fund?" → advice; "What are the 5-year returns?" → performance; "Exit load of ELSS?" → factual.

### 5B — LLM generation (`prompts.py`, `generator.py`)

1. **`prompts.py`**:
   - `SYSTEM_PROMPT` (architecture.md §9.4): use only the context; facts only; no advice, opinions, return figures or comparisons; ≤ 3 sentences; if the context lacks the answer, say exactly `NOT_FOUND`; respond with JSON `{"answer": str, "source_url": str}`.
   - `build_user_message(question, chunks)`: the question, then numbered context blocks:
     ```
     [1] source_url: https://groww.in/... | section: Exit load
     <chunk text>
     ```
   - Templates (each ≤ 3 sentences):
     - `REFUSAL`: "I can only share factual information about HDFC Mutual Fund schemes, not investment advice or recommendations. For guidance on choosing funds, please consult a SEBI-registered investment adviser. You can learn more here:" + `EDUCATION_URL`
     - `PERFORMANCE`: "I don't compute or compare returns. Please refer to the official factsheet for performance details:" + factsheet URL (that scheme's URL, or the AMC URL if no scheme was detected)
     - `PII_BLOCKED`: the message in architecture.md §9.2
     - `NO_INFO`: "I couldn't find that in my official sources. I can answer questions about expense ratio, exit load, minimum SIP, lock-in, riskometer and benchmark for HDFC Large Cap, Flexi Cap, ELSS Tax Saver and Mid Cap funds." + `FALLBACK_URL`
     - `NEED_SCHEME`: "Which fund do you mean: HDFC Large Cap, Flexi Cap, ELSS Tax Saver or Mid Cap?" + `AMC_URL`
2. **`generator.call_llm(question, chunks) -> dict`:**
   ```python
   from groq import Groq

   client = Groq(api_key=config.GROQ_API_KEY)
   resp = client.chat.completions.create(
       model=config.LLM_MODEL,
       messages=[{"role": "system", "content": SYSTEM_PROMPT},
                 {"role": "user", "content": build_user_message(question, chunks)}],
       temperature=0,
       max_tokens=400,
       response_format={"type": "json_object"},
   )
   raw = resp.choices[0].message.content
   ```

   - Strip any `<think>…</think>` block before `json.loads`. If Groq supports turning off reasoning for this model (e.g. a `reasoning_effort` / `reasoning_format` parameter), use it; otherwise stripping is enough.
   - On API errors or timeouts, return `None`; the orchestrator then responds with `no_info` plus a "temporarily unavailable" note.

### 5C — Output validation and orchestration

1. **`validate_output(llm_json, chunks) -> (answer, source_url) | None`:**
   - Return `None` if the JSON is invalid, the answer is empty, or the answer is `NOT_FOUND`.
   - If `source_url` is not in `CORPUS_URLS` **or** not among the retrieved chunks' URLs, replace it with the top chunk's URL.
   - Truncate to the first 3 sentences.
   - Return `None` if the answer contains advice or return-claim patterns (`\bshould (you|I)\b`, `\brecommend`, `% returns?`, `\bCAGR\b`, `\breturned\b`).
2. **`answer(question) -> ChatResponse`**, following the order in architecture.md §9.1:
   ```python
   def answer(question: str) -> ChatResponse:
       q = question.strip()[: config.MAX_QUESTION_LENGTH]
       if detect_pii(q):                      return templated("pii_blocked", source=None)
       intent = classify_intent(q)
       if intent == "advice":                 return templated("refusal", source=config.EDUCATION_URL)
       if intent == "performance":            return templated("performance", source=factsheet_for(q))
       result = retrieve(q)
       if result.needs_scheme:                return templated("no_info", NEED_SCHEME, config.AMC_URL)
       if not result.chunks:                  return templated("no_info", NO_INFO, config.FALLBACK_URL)
       out = validate_output(call_llm(q, result.chunks), result.chunks)
       if out is None:                        return templated("no_info", NO_INFO, config.FALLBACK_URL)
       text, url = out
       fetched = next(c.metadata["fetched_at"] for c in result.chunks if c.metadata["url"] == url)
       return ChatResponse(type="answer", answer=text, source_url=url,
                           last_updated=f"Last updated from sources: {fetched}")
   ```

   Templated responses use the latest `fetched_at` from `documents.jsonl` for `last_updated` (`None` for `pii_blocked`).
3. **Logging:** log only the response `type`, the detected scheme and latency. **Never log the question text when PII was detected.**
4. **`scripts/ask.py`:** a CLI wrapper, `python -m scripts.ask "Exit load of HDFC Mid Cap?"`, that pretty-prints the `ChatResponse`.

### Run

```bash
pytest tests/test_guardrails.py
python -m scripts.ask "What is the expense ratio of HDFC Large Cap Fund?"
python -m scripts.ask "Should I buy HDFC Mid Cap Fund?"
python -m scripts.ask "What were the 3-year returns of HDFC ELSS?"
python -m scripts.ask "My PAN is ABCDE1234F, what is my balance?"
python -m scripts.ask "How do I download my capital gains statement?"
python -m scripts.ask "What is the exit load?"
```

### Exit criteria

- [ ] `pytest tests/test_guardrails.py` passes.
- [ ] Factual answers: ≤ 3 sentences, exactly one corpus URL, a "Last updated from sources" line, and facts that match Phase 1 data.
- [ ] Advice → `refusal` with an educational link; returns → `performance` with a factsheet link; PII → `pii_blocked`, with no LLM call made (verify via logs).
- [ ] Out-of-scope / unsupported questions → `no_info`, never an invented answer.
- [ ] The statement-download question gives either a grounded answer or `no_info` (record which in PRD open question 1).

---

## Phase 6 — API and UI

**Goal:** expose `answer()` over HTTP and build the chat UI described in PRD §6 and architecture.md §11.

### Files

```
src/api/main.py
public/index.html
public/styles.css
public/app.js
```

### 6A — API (`src/api/main.py`)

1. FastAPI app:
   - `POST /api/chat`: body `ChatRequest{question}`; validates that it is non-empty and ≤ 500 characters (HTTP 422 otherwise); returns `answer(question)`.
   - `GET /api/meta`: `{examples: EXAMPLE_QUESTIONS, last_updated, disclaimer: DISCLAIMER}`.
   - `GET /health`: `{"status": "ok", "chunks": collection.count()}`.
   - `app.mount("/", StaticFiles(directory="public", html=True))`, mounted **after** the API routes.
2. On startup, warm up the embedding model and Chroma collection so the first question isn't slow.
3. Run with:
   ```bash
   uvicorn src.api.main:app --reload --port 8000
   ```

### 6B — UI (`public/`)

1. **Layout (`index.html`):** a header (title, "Facts-only" badge), a scrollable `<main id="chat">`, and a fixed bottom bar with an auto-growing `<textarea>`, a send button, and the persistent disclaimer line under it.
2. **Empty state:** welcome line ("Hi! Ask me facts about HDFC Mutual Fund schemes."), 3 example chips loaded from `/api/meta`, and the note **"Facts-only. No investment advice."** It is hidden after the first message.
3. **Messages (`app.js`):**
   - User bubble aligned right; assistant bubble aligned left.
   - Assistant bubble: answer text, a **Source** chip (`<a target="_blank" rel="noopener noreferrer">` showing the page name), and a muted "Last updated from sources: …" line.
   - `refusal` / `performance` / `no_info` / `pii_blocked` use a neutral info style with an icon (not error red).
   - A typing indicator (three dots) while waiting; auto-scroll to the newest message.
   - Enter sends, Shift+Enter adds a newline; the send button is disabled while a request is in flight or the input is empty.
   - **Client-side PII pre-check** using the same regexes as 5A: show an inline warning and don't send. The server check remains authoritative.
   - Render all text with `textContent` (never `innerHTML` with response data) to avoid XSS.
4. **Styling (`styles.css`):**
   - CSS variables for colors; white background, one green accent, gray text hierarchy, 12–16 px rounded cards, subtle shadows, system font stack.
   - Max content width ~760 px, centered.
   - Responsive down to 360 px width; the input bar stays fixed on mobile.
   - Do not use the Groww logo or trademarks.

### Exit criteria

- [ ] `uvicorn` starts; `/health` reports the chunk count.
- [ ] The empty state shows the welcome line, 3 working example chips, and the "Facts-only. No investment advice." note.
- [ ] The input is at the bottom, answers appear above, and the disclaimer is always visible.
- [ ] Every answer shows one clickable source link and the "Last updated" line.
- [ ] Refusal, performance, PII and no-info responses each display correctly.
- [ ] Usable at mobile width (check browser devtools at 375 px).

---

## Phase 7 — Testing and Polish

**Goal:** confidence that every PRD acceptance criterion holds, plus a clean handover and demo.

### Tasks

1. **End-to-end tests (`tests/test_e2e.py`)** using FastAPI's `TestClient` against `/api/chat`, one case per PRD scenario:

   | Input                                    | Expected `type` | Extra assertions                                           |
   | ---------------------------------------- | ----------------- | ---------------------------------------------------------- |
   | Expense ratio of HDFC Large Cap?         | `answer`        | ≤ 3 sentences, URL = Large Cap page, has `last_updated` |
   | ELSS lock-in?                            | `answer`        | mentions 3 years, URL = ELSS page                          |
   | Minimum SIP for HDFC Mid Cap?            | `answer`        | URL = Mid Cap page                                         |
   | Exit load of HDFC Flexi Cap?             | `answer`        | URL = Flexi Cap page                                       |
   | Benchmark / riskometer of a scheme       | `answer`        | correct scheme URL                                         |
   | Should I buy HDFC Mid Cap?               | `refusal`       | `source_url` = `EDUCATION_URL`                         |
   | 5-year returns of HDFC ELSS?             | `performance`   | factsheet URL, no `%` figures in the answer              |
   | Message containing a PAN / phone / email | `pii_blocked`   | `source_url` is `None`                                 |
   | Capital of France?                       | `no_info`       | fallback URL                                               |
   | Exit load? (no scheme)                   | `no_info`       | asks which scheme                                          |

   Mark tests that hit Groq with `@pytest.mark.llm` so they can be skipped offline (`pytest -m "not llm"`).
2. **Acceptance review:** go through PRD §10 line by line and tick each item with evidence (test name or screenshot).
3. **`README.md`** at the project root: what it is, setup (`venv`, `.env`), `python scripts/ingest.py`, `uvicorn …`, how to run tests, the RAG phase overview with links to `data/architecture.md`, and known limitations.
4. **`scripts/ingest.py`:** runs `loader.run()` → `chunker.run()` → `embedder.run()` with a clear stage banner for each, so the 3 ingestion phases are visible in a demo.
5. **Pin dependencies:** top-level versions pinned in `requirements.txt` (runtime) and `requirements-dev.txt` (dev), mirrored in `pyproject.toml`; `uv lock` regenerates `uv.lock` after any change.
6. **Demo script** (in the README): ingest → ask 3 example questions → advice question → PII question → show the source links.
7. **Close the PRD open questions** with the findings from Phases 0, 1 and 5, and update `config.py` links accordingly.

### Run

```bash
python scripts/ingest.py
pytest
uvicorn src.api.main:app --port 8000
```

### Exit criteria

- [ ] `pytest` is fully green (including `llm`-marked tests with a valid key).
- [ ] Every PRD §10 acceptance criterion is checked off with evidence.
- [ ] A fresh clone can be set up and demoed by following the README alone.

---

## Appendix A — Command Cheat Sheet

```bash
source .venv/bin/activate
python -m scripts.check_groq                      # Phase 0
python -m src.phase1_loading.loader [--use-cache] # Phase 1
python -m src.phase2_chunking.chunker             # Phase 2
python -m src.phase3_embedding.embedder           # Phase 3
python -m scripts.eval_retrieval                  # Phase 4
python -m scripts.ask "your question"             # Phase 5
uvicorn src.api.main:app --reload --port 8000     # Phase 6
python scripts/ingest.py                          # Phases 1–3 in one go
pytest                                            # all tests
```

## Appendix B — Decisions Pending (from PRD §11)

| # | Question                                          | Resolved in           | Affects                                   |
| - | ------------------------------------------------- | --------------------- | ----------------------------------------- |
| 1 | Statement-download info available on the 5 pages? | Phase 1 / 5           | `NO_INFO` behavior, possibly the corpus |
| 2 | Educational link for refusals                     | Before Phase 5        | `config.EDUCATION_URL`                  |
| 3 | Factsheet link for performance questions          | Phase 1 (check pages) | `config.FACTSHEET_URLS`                 |
| 4 | Exact Groq model ID                               | Phase 0               | `config.LLM_MODEL`                      |
