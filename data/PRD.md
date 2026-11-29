# PRD: HDFC Mutual Fund FAQ Assistant (Groww)

| | |
|---|---|
| **Project type** | Demo / working prototype |
| **Platform reference** | Groww — https://groww.in/ |
| **AMC in scope** | HDFC Mutual Fund |
| **Status** | Draft |

---

## 1. Overview

A small FAQ assistant that answers **factual** questions about selected HDFC Mutual Fund schemes — expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, and how to download statements — using **only** the official public pages listed in this document.

Every answer cites exactly one source link. The assistant never gives investment advice.

## 2. Target Users

- **Retail investors** comparing mutual fund schemes.
- **Support / content teams** answering repetitive mutual fund questions.

## 3. Goals and Non-Goals

### Goals
- Answer factual scheme questions accurately from the defined corpus.
- Cite one clear source link in every answer.
- Politely refuse opinion or portfolio questions.
- Provide a clean, professional chat UI that Groww could plausibly ship.
- Make each RAG stage (Loading, Chunking, Embedding, Retrieval) an explicit, separate part of the architecture.

### Non-Goals
- Investment advice, recommendations, or buy/sell/hold guidance.
- Computing or comparing returns, or any performance claims.
- Handling user accounts or any personal data.
- Crawling beyond the five pages listed below.

## 4. Scope: Source Corpus

One AMC (HDFC Mutual Fund) and four schemes under it.

| # | Page | URL |
|---|------|-----|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

> **Crawl rule:** Load only these five URLs. Do **not** follow or scrape internal links or any other pages.

## 5. Functional Requirements

### FR-1: Factual Q&A
The assistant answers factual queries only, for example:
- "What is the expense ratio of HDFC Large Cap Fund?"
- "What is the ELSS lock-in period?"
- "What is the minimum SIP amount?"
- "What is the exit load?"
- "What is the riskometer level / benchmark?"
- "How do I download my capital-gains statement?"

### FR-2: Citation
Every answer includes **exactly one** clear source link from the corpus.

### FR-3: Refusal of opinion / portfolio questions
Questions such as "Should I buy/sell?" or "Which fund is best for me?" are refused with a polite, facts-only message plus a relevant educational link.

### FR-4: Performance questions
The assistant does not compute or compare returns. If asked about performance, it links to the official factsheet instead.

### FR-5: PII protection
The assistant must not accept or store PAN, Aadhaar, account numbers, OTPs, email addresses, or phone numbers. Input containing such data is rejected with a short notice and is not logged or sent to the LLM.

### FR-6: Answer format
- At most **3 sentences**.
- One source link.
- Footer line: `Last updated from sources: <date>` (the date the corpus was last loaded).

## 6. UI Requirements

- **Layout:** Chat layout similar to Claude / ChatGPT — conversation on top, question input box fixed at the bottom.
- **Empty state:**
  - A welcome line.
  - Three clickable example questions.
  - Note: **"Facts-only. No investment advice."**
- **Disclaimer:** A persistent disclaimer snippet (facts-only, no advice) visible in the UI.
- **Look and feel:** Professional and polished, suitable for a product like Groww.

## 7. Key Constraints

| Constraint | Requirement |
|---|---|
| **Public sources only** | Only the listed public pages. No app back-end screenshots, no third-party blogs. |
| **No PII** | Never accept or store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers. |
| **No performance claims** | No computing or comparing returns; link to the official factsheet if asked. |
| **Clarity and transparency** | Answers ≤ 3 sentences, with "Last updated from sources: <date>". |

## 8. Architecture

The system is a Retrieval-Augmented Generation (RAG) pipeline. Each stage is explicit in the code and built as its own implementation phase.

```
 5 Groww URLs
      │
      ▼
┌─────────────┐   ┌─────────────┐   ┌─────────────┐   ┌─────────────┐   ┌─────────────┐
│ 1. Loading  │──▶│ 2. Chunking │──▶│ 3. Embedding│──▶│ 4. Retrieval│──▶│ 5. Generation│
│ fetch+clean │   │ split text  │   │ MiniLM →    │   │ top-k from  │   │ Groq LLM +  │
│ page text   │   │ + metadata  │   │ ChromaDB    │   │ ChromaDB    │   │ guardrails  │
└─────────────┘   └─────────────┘   └─────────────┘   └─────────────┘   └─────────────┘
                                                                              │
                                                                              ▼
                                                                        6. Chat UI
```

| Phase | Stage | Responsibility |
|---|---|---|
| 1 | **Loading** | Fetch the five URLs, extract clean text, record source URL and fetch date. |
| 2 | **Chunking** | Split documents into chunks with metadata (source URL, scheme name, section). Strategy chosen by the implementing agent. |
| 3 | **Embedding** | Embed chunks with `all-MiniLM-L6-v2` and store them in ChromaDB. |
| 4 | **Retrieval** | Embed the user query and fetch the top-k relevant chunks from ChromaDB. |
| 5 | **Generation** | Send retrieved context to the LLM with guardrails: facts only, ≤ 3 sentences, one citation, refusal and PII handling. |
| 6 | **UI** | Chat interface per Section 6. |

## 9. Tech Stack

| Component | Choice |
|---|---|
| Embedding model | `all-MiniLM-L6-v2` |
| Vector database | ChromaDB |
| LLM provider | Groq (API keys: https://console.groq.com/keys) |
| LLM model | `qwen/qwen3.8-27b` |
| Chunking strategy | Implementing agent's choice (document the rationale) |

## 10. Acceptance Criteria

- [ ] Only the five listed URLs are loaded; no internal links are followed.
- [ ] Loading, Chunking, Embedding, and Retrieval are separate, clearly named modules / phases.
- [ ] Each factual answer is ≤ 3 sentences, cites one corpus link, and shows "Last updated from sources: <date>".
- [ ] "Should I buy/sell?"-style questions get a polite refusal with an educational link.
- [ ] Return / performance questions get a factsheet link, not numbers.
- [ ] Inputs containing PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers are rejected and not stored.
- [ ] The UI shows a welcome line, three example questions, the "Facts-only. No investment advice." note, and a disclaimer, with the input box at the bottom.

## 11. Open Questions

1. **Statement downloads:** The five pages may not explain how to download capital-gains or account statements. If they don't, should the assistant say it doesn't have that information, or may one extra official page be added to the corpus?
   - *Finding (Phase 1):* none of the five pages covers statement downloads. **Current behavior:** the assistant replies "not in sources". **Decision still needed:** add one official page, or keep this behavior.
2. **Educational link for refusals:** Which official public page should refusals link to (e.g., the AMC overview page, or an investor-education page from SEBI / AMFI)?
   - *Current default:* the AMC overview page (`config.EDUCATION_URL`). **Decision still needed.**
3. **Factsheet link:** Is the official factsheet reachable from the five pages, or does its URL need to be added as a fixed link?
   - *Finding (Phase 1):* no factsheet link on the pages (the SID link only points to hdfcfund.com). *Current default:* performance questions link to the scheme's Groww page (`config.FACTSHEET_URLS`). **Decision still needed** if a real factsheet URL is required.
4. **LLM model ID:** Confirm `qwen/qwen3.8-27b` is the exact model ID available on Groq before implementation.
   - **Resolved (Phase 0):** the model is available on Groq under this exact ID.
