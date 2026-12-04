# Disclaimer snippet (as shown in the UI)

The live prototype (https://chatbotmutualfund.vercel.app) shows this disclaimer in three places. The text below is copied exactly from [`public/index.html`](public/index.html).

## 1. Persistent footer (always visible under the question box)

> Facts-only. No investment advice. Information is sourced from official public pages (Groww, HDFC Mutual Fund, SEBI, AMFI) and may change; please verify before investing. Do not share personal details.

## 2. Welcome screen note (under the three example questions)

> Facts-only. No investment advice.

## 3. Header badge

> **Facts-only**
> *(tooltip: "This assistant shares facts only. It does not give investment advice.")*

## How the assistant enforces it

- **No advice:** questions like "Should I buy/sell…?" or "Which fund is best?" get a polite refusal that suggests a SEBI-registered investment adviser and includes an educational link.
- **No performance claims:** the assistant never calculates, quotes or compares returns. It points to the official scheme page and factsheet instead.
- **No personal data:** PAN, Aadhaar, account numbers, OTPs, email addresses and phone numbers are blocked in the browser before sending, and again on the server. They are never logged, stored or sent to the LLM.
- **Transparency:** every answer is 3 sentences or fewer, cites exactly one source link, and ends with "Last updated from sources: <date>".
