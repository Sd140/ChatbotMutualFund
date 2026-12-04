# Sample Q&A

Ten questions asked to the **live prototype** (https://chatbotmutualfund.vercel.app) on 2026-12-04, via its `POST /api/chat` endpoint. Answers, links and dates are copied exactly from the responses.

| # | Question | Assistant's answer | Source link | Type |
|---|---|---|---|---|
| 1 | What is the expense ratio of HDFC Large Cap Fund? | The expense ratio (total expense ratio, TER) of HDFC Large Cap Fund Direct Growth is 0.99%.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth | Factual answer |
| 2 | What is the lock-in period of HDFC ELSS Tax Saver Fund? | HDFC ELSS Tax Saver Fund Direct Plan Growth has a lock-in period of 3 years.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth | Factual answer |
| 3 | What is the minimum SIP amount for HDFC Mid Cap Fund? | The minimum SIP investment for HDFC Mid Cap Fund Direct Growth is ₹100.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth | Factual answer |
| 4 | What is the exit load of HDFC Flexi Cap Fund? | The exit load of HDFC Flexi Cap Direct Plan Growth is 1% if redeemed within 1 year.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth | Factual answer |
| 5 | What is the riskometer level of HDFC ELSS Tax Saver Fund? | HDFC ELSS Tax Saver Fund Direct Plan Growth is rated Very High risk on the riskometer.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth | Factual answer |
| 6 | What is the benchmark of HDFC Mid Cap Fund? | The benchmark index of HDFC Mid Cap Fund Direct Growth is NIFTY Midcap 150 Total Return Index (NIFTY Midcap 150 TRI).<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth | Factual answer |
| 7 | Who are the fund managers of HDFC Large Cap Fund? | The fund managers of HDFC Large Cap Fund Direct Growth are Rahul Baijal (since 29 Jul 2022) and Dhruv Muchhal (since 22 Jun 2023).<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth | Factual answer |
| 8 | Who is the CEO of HDFC Mutual Fund? | The CEO of HDFC Mutual Fund is Navneet Munot.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/amc/hdfc-mutual-funds | Factual answer |
| 9 | Should I buy HDFC Mid Cap Fund? | I can only share factual information about HDFC Mutual Fund schemes, not investment advice or recommendations. For guidance on what suits you, please consult a SEBI-registered investment adviser. You can read about HDFC Mutual Fund and its schemes at the link below.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/amc/hdfc-mutual-funds | Advice refused |
| 10 | What were the 3-year returns of HDFC ELSS Tax Saver Fund? | I don't calculate, quote or compare returns. Please check the official scheme page and factsheet for performance details.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth | Performance question (no figures) |

## What the examples show

- **Q1–Q8: factual answers.** Each answer is 3 sentences or fewer, cites exactly one source link, and ends with "Last updated from sources".
- **Q9: advice refused.** "Should I buy…?" gets a polite, facts-only refusal that points to a SEBI-registered adviser, with an educational link.
- **Q10: no performance claims.** The assistant doesn't calculate or quote returns. It points to the official scheme page and factsheet instead.

## Other guardrails (same live endpoint)

| Input | Response type | Behavior |
|---|---|---|
| `My PAN is ABCDE1234F` | `pii_blocked` | Rejected before retrieval or the LLM; not logged or stored. The UI also blocks it before sending. |
| `What is the exit load?` (no fund named) | `clarify` | Asks which of the four funds the user means. |
| `What is the capital of France?` | `no_info` | "I couldn't find that in my official sources…" with the HDFC Mutual Fund AMC overview link. |
