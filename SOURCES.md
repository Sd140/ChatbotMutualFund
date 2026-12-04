# Source list

The 15 official, public URLs that make up the assistant's corpus. Machine-readable copy: [sources.csv](sources.csv).

- **Scope:** one AMC, HDFC Mutual Fund, and four schemes (Large Cap, Flexi Cap, ELSS Tax Saver and Mid Cap), all Direct Plan – Growth.
- **Rules:**
  - Only public pages from Groww, HDFC Mutual Fund, its registrar CAMS, and the regulator and industry body (SEBI and AMFI) are used.
  - No third-party blogs and no app back-end screenshots.
  - Only these exact URLs are loaded; links on them are not followed.
- **All 15 URLs were checked on 2026-12-04 and returned HTTP 200.**

## Scheme pages (Groww): ingested and live

| # | Source | URL | Used for |
|---|---|---|---|
| 1 | HDFC Mutual Fund, AMC overview | https://groww.in/mutual-funds/amc/hdfc-mutual-funds | AMC facts (fund house, CEO, CIO, trustees, AUM), how to invest |
| 2 | HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth | Expense ratio, exit load, minimum SIP, riskometer, benchmark, fund managers |
| 3 | HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth | Same facts as above |
| 4 | HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth | Lock-in (3 years) plus the same facts |
| 5 | HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth | Same facts as above |

## Official HDFC Mutual Fund documents

| # | Source | URL | Used for |
|---|---|---|---|
| 6 | HDFC MF Factsheet, Oct 31 2026 | [PDF](https://files.hdfcfund.com/s3fs-public/2026-11/HDFC%20MF%20Factsheet%20-%2031st%20Oct%202026.pdf) | Factsheet link for performance and returns questions |
| 7 | Key Information Memorandum, HDFC Large Cap Fund (May 30 2025) | [PDF](https://files.hdfcfund.com/s3fs-public/KIM/2025-05/KIM%20-%20HDFC%20Large%20Cap%20Fund%20dated%20May%2030,%202025.pdf) | Official scheme terms |
| 8 | Scheme Summary Document, HDFC Flexi Cap Fund (Aug 2026) | [PDF](https://files.hdfcfund.com/s3fs-public/scheme_summary/2026-08/HDFCEQ_1786689286.pdf) | Official scheme terms |
| 9 | Key Information Memorandum, HDFC ELSS Tax Saver (June 28 2024) | [PDF](https://files.hdfcfund.com/s3fs-public/KIM/2024-06/KIM%20-%20HDFC%20ELSS%20Tax%20saver%20dated%20June%2028,%202024.pdf) | ELSS 3-year lock-in, Section 80C |
| 10 | Key Information Memorandum, HDFC Mid Cap Fund (Nov 21 2025) | [PDF](https://files.hdfcfund.com/s3fs-public/KIM/2025-11/KIM%20-%20HDFC%20Mid%20Cap%20Fund%20dated%20November%2021,%202025_1.pdf) | Official scheme terms |

## Statements

| # | Source | URL | Used for |
|---|---|---|---|
| 11 | CAMS, Capital Gain & Capital Loss Statement (CAMS is HDFC MF's registrar) | https://www.camsonline.com/Investors/Statements/Capital-Gain&Capital-Loss-statement | How to get a capital-gains statement |
| 12 | Groww Help Centre, Profit/Loss statement for tax | https://groww.in/help/my-account/ma-others/where-can-i-get-the-profit-loss-statement-for-tax | How to download the capital-gains statement on Groww |

## Investor education (regulator and industry body)

| # | Source | URL | Used for |
|---|---|---|---|
| 13 | AMFI, Risk-o-meter | https://www.amfiindia.com/online-center/risk-o-meter | What the riskometer levels mean |
| 14 | AMFI, Investor Corner | https://www.amfiindia.com/investor | Educational link for refusals |
| 15 | SEBI, Investor Education Reading Material | https://investor.sebi.gov.in/iematerial.html | Educational link for refusals |

## Notes

- **Ingestion status:** sources 1–5 power the live prototype today. Sources 6–15 are being added to the corpus; [sources.csv](sources.csv) tracks this in its `ingested` column.
- **Why PDFs for HDFC:** hdfcfund.com scheme pages (for example `https://www.hdfcfund.com/explore/mutual-funds/hdfc-large-cap-fund/direct`) block automated requests with HTTP 403. The same official information comes from HDFC's published KIM, SID summary and factsheet PDFs on `files.hdfcfund.com`, which can be fetched.
