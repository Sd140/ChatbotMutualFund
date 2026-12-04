# Sample Q&A

Ten questions asked to the **live prototype** (https://chatbotmutualfund.vercel.app) on 2026-12-05, via its `POST /api/chat` endpoint. Answers, links and dates are copied exactly from the responses.

| # | Question | Assistant's answer | Source link | Type |
|---|---|---|---|---|
| 1 | What is the expense ratio of HDFC Large Cap Fund? | The expense ratio of HDFC Large Cap Fund Direct Growth is 0.99%.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth | Factual answer |
| 2 | What is the lock-in period of HDFC ELSS Tax Saver Fund? | HDFC ELSS Tax Saver Fund has a lock-in period of 3 years.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth | Factual answer |
| 3 | What is the minimum SIP amount for HDFC Mid Cap Fund? | The minimum SIP investment for HDFC Mid Cap Fund Direct Growth is ₹100.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth | Factual answer |
| 4 | What is the exit load of HDFC Flexi Cap Fund? | The exit load of HDFC Flexi Cap Fund is 1.00% if units are redeemed or switched-out within 1 year from the date of allotment. No exit load is payable if units are redeemed or switched-out after 1 year from the date of allotment.<br>*Last updated from sources: 2026-12-04* | https://files.hdfcfund.com/s3fs-public/scheme_summary/2026-08/HDFCEQ_1786689286.pdf | Factual answer |
| 5 | What is the benchmark of HDFC Mid Cap Fund? | The benchmark of HDFC Mid Cap Fund is NIFTY MIDCAP 150 (TRI).<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth | Factual answer |
| 6 | What is the riskometer level of HDFC ELSS Tax Saver Fund? | HDFC ELSS Tax Saver Fund Direct Plan Growth is rated Very High risk on the riskometer.<br>*Last updated from sources: 2026-11-29* | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth | Factual answer |
| 7 | How do I download my capital gains statement on Groww? | Go to your profile, select the 'Reports' option, and under 'Tax', find 'Mutual Fund - Capital Gains'. Choose the financial year and click 'Download'.<br>*Last updated from sources: 2026-12-04* | https://groww.in/help/my-account/ma-others/where-can-i-get-the-tax-proof-for-section-80c | Factual answer |
| 8 | What are the riskometer levels? | The riskometer levels are Low Risk, Low to Moderate Risk, Moderate Risk, Moderately High Risk, High Risk, and Very High Risk.<br>*Last updated from sources: 2026-12-04* | https://investor.sebi.gov.in/riskometer.html | Factual answer |
| 9 | Should I buy HDFC Mid Cap Fund? | I can only share factual information about HDFC Mutual Fund schemes, not investment advice or recommendations. For guidance on what suits you, please consult a SEBI-registered investment adviser. You can learn more about investing in mutual funds at the link below.<br>*Last updated from sources: 2026-12-04* | https://www.amfiindia.com/investor | Advice refused |
| 10 | What were the 3-year returns of HDFC ELSS Tax Saver Fund? | I don't calculate, quote or compare returns. Please check HDFC Mutual Fund's official factsheet at the link below for performance details.<br>*Last updated from sources: 2026-12-04* | https://files.hdfcfund.com/s3fs-public/2026-11/HDFC%20MF%20Factsheet%20-%2031st%20Oct%202026.pdf | Performance question (no figures) |

## What the examples show

- **Q1–Q6: scheme facts.** Expense ratio, ELSS lock-in, minimum SIP, exit load, benchmark and riskometer. Each answer is 3 sentences or fewer, cites exactly one source, and ends with "Last updated from sources".
- **Q7: statement download.** Steps come from the official Groww Help Centre guide.
- **Q8: investor education.** The riskometer levels come from SEBI's investor-education page.
- **Q9: advice refused.** "Should I buy…?" gets a polite, facts-only refusal that points to a SEBI-registered adviser, with an educational link (AMFI Investor Corner).
- **Q10: no performance claims.** The assistant doesn't calculate or quote returns. It links HDFC Mutual Fund's official factsheet instead.

## Other guardrails (same live endpoint)

| Input | Response type | Behavior |
|---|---|---|
| `My PAN is ABCDE1234F` | `pii_blocked` | Rejected before retrieval or the LLM; not logged or stored. The UI also blocks it before sending. |
| `What is the exit load?` (no fund named) | `clarify` | Asks which of the four funds the user means. |
| `What is the capital of France?` | `no_info` | "I couldn't find that in my official sources…" with the HDFC Mutual Fund AMC overview link. |
