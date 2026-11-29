"""Phase 1 — LOADING.

Fetches the 5 corpus pages listed in config.CORPUS (and nothing else) and turns
each one into a structured `Document` with `{heading, text}` sections.

Extraction path chosen after the Phase 1 spike: **Path A**.
Groww pages are Next.js and embed all page data in
`<script id="__NEXT_DATA__">` JSON, so facts are read from that JSON instead of
scraping visible HTML. Verified on 2026-11-29: robots.txt allows all 5 URLs.

What is deliberately NOT loaded (PRD: no performance claims):
  returns / sip_return / simple_return / return_stats (except the risk label),
  stats, analysis (pros/cons), peerComparison, holdings, groww_rating,
  and the per-fund return list on the AMC page.
`category_info.description` is also skipped: it is wrong for some funds
(e.g. it describes HDFC Mid Cap as a "Contra" fund).

Findings recorded for PRD open questions:
  Q1 (statement downloads): none of the 5 pages explains how to download
     account or capital-gains statements.
  Q3 (factsheet): no factsheet link on the pages; `sid_url` only points to
     the AMC homepage (https://www.hdfcfund.com).

Run:
    python -m src.phase1_loading.loader              # live fetch
    python -m src.phase1_loading.loader --use-cache  # reuse storage/raw/*.html
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.robotparser
from datetime import date, datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

from src import config
from src.models import Document, Section

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
TIMEOUT = 20
RETRIES = 2
DELAY_BETWEEN_REQUESTS = 1.5


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------
def _get(url: str) -> requests.Response:
    """GET with retries and backoff. Logs every request for auditability."""
    last_error: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            print(f"  GET {url}")
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last_error = exc
            if attempt < RETRIES:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}")


def load_robots() -> urllib.robotparser.RobotFileParser:
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(_get("https://groww.in/robots.txt").text.splitlines())
    return rp


def fetch(entry: dict, robots: urllib.robotparser.RobotFileParser | None, use_cache: bool) -> str:
    """Return the page HTML for a corpus entry, from cache or network."""
    raw_path = config.RAW_DIR / f"{entry['doc_id']}.html"
    if use_cache and raw_path.exists():
        print(f"  cache {raw_path.name}")
        return raw_path.read_text(encoding="utf-8")

    if robots is not None and not robots.can_fetch(USER_AGENT, entry["url"]):
        raise PermissionError(f"robots.txt disallows {entry['url']}")

    html = _get(entry["url"]).text
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(html, encoding="utf-8")
    return html


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _clean(text: str) -> str:
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    return text.strip()


_BLOCK_TAGS = ["p", "li", "ul", "ol", "div", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6"]


def _html_to_text(html: str) -> str:
    """HTML -> text where only block elements start new lines.

    Inline tags (<strong>, <a>, <span>) stay inside their sentence instead of
    being broken onto separate lines.
    """
    soup = BeautifulSoup(html or "", "lxml")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for block in soup.find_all(_BLOCK_TAGS):
        block.append("\n")
    text = _clean(soup.get_text(""))
    text = re.sub(r" +([,.:;!?])", r"\1", text)  # "functions :" -> "functions:"
    # Some Groww content blocks repeat whole paragraphs; keep the first copy.
    seen, lines = set(), []
    for line in text.split("\n"):
        key = line.strip().lower()
        if len(key) > 40 and key in seen:
            continue
        seen.add(key)
        lines.append(line)
    return "\n".join(lines)


def _format_inr(amount: float | int | str | None) -> str | None:
    """Indian digit grouping: 933671.14 -> '9,33,671.14'."""
    if amount in (None, ""):
        return None
    value = float(amount)
    whole, frac = f"{value:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        whole = f"{head},{tail}"
    return f"{whole}.{frac}" if frac != "00" else whole


IST = timezone(timedelta(hours=5, minutes=30))


def _iso_to_human(value: str | None) -> str | None:
    """'2012-12-31T18:30:00.000Z' -> '01 Jan 2013' (Groww stores IST midnight as UTC)."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    if dt.tzinfo is not None:
        dt = dt.astimezone(IST)
    return dt.strftime("%d %b %Y")


def _next_data(html: str) -> dict:
    tag = BeautifulSoup(html, "lxml").find("script", id="__NEXT_DATA__")
    if tag is None or not tag.string:
        raise ValueError(
            "__NEXT_DATA__ not found: page may now be client-rendered. "
            "Switch to Path B/C (see data/Implementation.md, Phase 1)."
        )
    return json.loads(tag.string)["props"]["pageProps"]


def _add(sections: list[Section], heading: str, *lines: str | None) -> None:
    body = "\n".join(line for line in lines if line)
    if body.strip():
        sections.append(Section(heading=heading, text=_clean(body)))


# ---------------------------------------------------------------------------
# Extraction: scheme pages
# ---------------------------------------------------------------------------
def extract_scheme(data: dict, entry: dict) -> tuple[str, list[Section]]:
    d = data["mfServerSideData"]
    name = d.get("scheme_name") or entry["scheme"]
    s: list[Section] = []

    _add(s, "Fund overview",
         f"{name} is a {d.get('category')} mutual fund in the "
         f"{d.get('sub_category')} category, offered by {d.get('fund_house')}.",
         f"Plan: {d.get('plan_type')}. Option: {d.get('scheme_type')}.",
         f"Launch date: {d.get('launch_date')}." if d.get("launch_date") else None)

    if d.get("expense_ratio"):
        _add(s, "Expense ratio",
             f"The expense ratio (total expense ratio, TER) of {name} is {d['expense_ratio']}%.")

    if d.get("exit_load"):
        load = d["exit_load"].strip()
        text = (f"{name} has no exit load (Nil)." if load.lower() == "nil"
                else f"Exit load of {name}: {load}")
        _add(s, "Exit load", text)

    sip, first, additional = (d.get("min_sip_investment"), d.get("min_investment_amount"),
                              d.get("mini_additional_investment"))
    _add(s, "Minimum investment (SIP and lump sum)",
         f"Minimum SIP investment for {name} is ₹{_format_inr(sip)}." if sip else None,
         f"Minimum first (lump sum) investment is ₹{_format_inr(first)}." if first else None,
         f"Minimum additional investment is ₹{_format_inr(additional)}." if additional else None,
         f"Minimum withdrawal amount is ₹{_format_inr(d['min_withdrawal'])}."
         if d.get("min_withdrawal") else None)

    lock = d.get("lock_in") or {}
    parts = [f"{v} {unit}" for unit, v in (("years", lock.get("years")),
                                           ("months", lock.get("months")),
                                           ("days", lock.get("days"))) if v]
    if parts:
        _add(s, "Lock-in period", f"{name} has a lock-in period of {' '.join(parts)}.")
    else:
        _add(s, "Lock-in period", f"No lock-in period is listed for {name}.")

    risk = None
    if d.get("return_stats"):
        risk = d["return_stats"][0].get("risk")  # matches the visible riskometer label
    risk = risk or d.get("nfo_risk")
    if risk:
        _add(s, "Riskometer (risk level)", f"{name} is rated {risk} risk on the riskometer.")

    if d.get("benchmark_name") or d.get("benchmark"):
        bm = d.get("benchmark_name") or d.get("benchmark")
        short = d.get("benchmark")
        _add(s, "Benchmark", f"The benchmark index of {name} is {bm}"
             + (f" ({short})." if short and short != bm else "."))

    managers = d.get("fund_manager_details") or []
    if managers:
        # Short fact section (names + since) so "who manages X?" retrieves it
        # precisely; biographies go to a separate prose section.
        names = []
        bios = []
        for m in managers:
            since = _iso_to_human(m.get("date_from"))
            names.append(f"{m.get('person_name')}" + (f" (since {since})" if since else ""))
            bio = [f"{m.get('person_name')}:"]
            if m.get("education"):
                bio.append(f"Education: {m['education']}")
            if m.get("experience"):
                bio.append(f"Experience: {m['experience']}")
            bios.append(" ".join(bio))
        if len(names) == 1:
            sentence = f"The fund manager of {name} is {names[0]}."
        else:
            sentence = (f"The fund managers of {name} are "
                        f"{', '.join(names[:-1])} and {names[-1]}.")
        _add(s, "Fund manager", sentence)
        _add(s, "Fund manager details", *bios)
    elif d.get("fund_manager"):
        _add(s, "Fund manager", f"The fund manager of {name} is {d['fund_manager']}.")

    if d.get("aum"):
        _add(s, "Fund size (AUM)",
             f"The fund size (assets under management) of {name} is ₹{_format_inr(d['aum'])} Cr.")

    if d.get("nav") and d.get("nav_date"):
        _add(s, "NAV", f"The latest NAV of {name} as of {d['nav_date']} is ₹{_format_inr(d['nav'])}.")

    if d.get("description"):
        _add(s, "Investment objective", d["description"])

    if d.get("stamp_duty"):
        _add(s, "Stamp duty", f"Stamp duty on investment: {d['stamp_duty']}.")

    tax = (d.get("category_info") or {}).get("tax_impact")
    if tax:
        _add(s, "Tax implication", tax)

    rta = d.get("rta_details") or {}
    if rta.get("rta_name"):
        _add(s, "Registrar and transfer agent",
             f"The registrar and transfer agent (RTA) for {name} is {rta['rta_name']}"
             + (f" (website: {rta['website']})." if rta.get("website") else "."))

    if d.get("sid_url"):
        _add(s, "Scheme Information Document",
             f"The Scheme Information Document (SID) for {name} is available from the AMC "
             f"website: {d['sid_url']}")

    return name, s


# ---------------------------------------------------------------------------
# Extraction: AMC overview page
# ---------------------------------------------------------------------------
def extract_amc(data: dict, entry: dict) -> tuple[str, list[Section]]:
    blocks = data["amcMainPageData"]
    amc = next((b for b in blocks if "key_information" in b), {})
    general = next((b for b in blocks if "content_list" in b), {})
    name = entry["scheme"]
    s: list[Section] = []

    ki = amc.get("key_information") or {}
    if ki:
        def join(v):
            return ", ".join(v) if isinstance(v, list) else v
        _add(s, "Key information about HDFC Mutual Fund",
             f"Fund house: {ki.get('fund_house')}." if ki.get("fund_house") else None,
             f"Incorporation date: {_iso_to_human(ki.get('amc_incorporation_date'))}."
             if ki.get("amc_incorporation_date") else None,
             f"Sponsors: {join(ki['sponsor_name'])}." if ki.get("sponsor_name") else None,
             f"Trustee organisation: {ki['trustee_organisation']}." if ki.get("trustee_organisation") else None,
             f"Trustees: {join(ki['name_of_trustee'])}." if ki.get("name_of_trustee") else None,
             f"Managing Director: {ki['md']}." if ki.get("md") else None,
             f"CEO: {ki['ceo']}." if ki.get("ceo") else None,
             f"CIO: {ki['cio']}." if ki.get("cio") else None,
             f"Compliance officer: {ki['compliance_officer']}." if ki.get("compliance_officer") else None,
             f"Investor service officer: {ki['investor_service_officer']}."
             if ki.get("investor_service_officer") else None,
             f"Total AUM: ₹{_format_inr(ki['total_aum'])} Cr." if ki.get("total_aum") else None,
             f"Address: {ki['address']}." if ki.get("address") else None)

    for block in amc.get("contentList") or []:
        _add(s, block.get("title") or "About HDFC Mutual Fund", _html_to_text(block.get("content")))

    for block in general.get("content_list") or []:
        _add(s, block.get("title") or "About AMCs", _html_to_text(block.get("content")))

    return name, s


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def extract(html: str, entry: dict, fetched_at: str) -> Document:
    data = _next_data(html)
    raw_json = config.RAW_DIR / f"{entry['doc_id']}.json"
    raw_json.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    if entry["page_type"] == "amc":
        title, sections = extract_amc(data, entry)
    else:
        title, sections = extract_scheme(data, entry)

    # De-duplicate identical sections, keep page order.
    seen, unique = set(), []
    for sec in sections:
        key = (sec.heading, sec.text)
        if key not in seen:
            seen.add(key)
            unique.append(sec)

    return Document(doc_id=entry["doc_id"], url=entry["url"], scheme=entry["scheme"],
                    page_type=entry["page_type"], title=title, sections=unique,
                    fetched_at=fetched_at)


def run(use_cache: bool = False) -> list[Document]:
    print("=== Phase 1: LOADING ===")
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    needs_network = not use_cache or any(
        not (config.RAW_DIR / f"{e['doc_id']}.html").exists() for e in config.CORPUS)
    robots = load_robots() if needs_network else None

    fetched_at = date.today().isoformat()
    documents: list[Document] = []
    for i, entry in enumerate(config.CORPUS):
        html = fetch(entry, robots, use_cache)
        doc = extract(html, entry, fetched_at)
        documents.append(doc)
        print(f"  ✔ {doc.title}: {len(doc.sections)} sections")
        if needs_network and i < len(config.CORPUS) - 1:
            time.sleep(DELAY_BETWEEN_REQUESTS)

    with config.DOCUMENTS_FILE.open("w", encoding="utf-8") as f:
        for doc in documents:
            f.write(doc.model_dump_json() + "\n")
    print(f"Wrote {len(documents)} documents to {config.DOCUMENTS_FILE.relative_to(config.ROOT)}")
    return documents


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase 1: load the corpus pages.")
    parser.add_argument("--use-cache", action="store_true",
                        help="reuse storage/raw/*.html instead of fetching")
    args = parser.parse_args()
    run(use_cache=args.use_cache)
    return 0


if __name__ == "__main__":
    sys.exit(main())
