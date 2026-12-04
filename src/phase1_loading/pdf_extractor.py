"""Phase 1 — LOADING: extraction for the official HDFC Mutual Fund PDFs.

Turns the raw bytes of a corpus PDF into `(title, sections)` for the loader.

Two source types (see `config.CORPUS`):
  * ``pdf_scheme_doc`` — single-scheme documents: Key Information Memoranda
    (KIM) and the AMFI-format Scheme Summary Document. Both are mostly
    "Field | Details" tables, so a label-driven parser maps each field to a
    short, self-describing section ("As per the KIM dated ..., the exit load of
    HDFC Large Cap Fund is ...").
      - KIMs with numbered headings ("13. Benchmark Index") are parsed from
        plain text; KIMs laid out as a two-column table (ELSS) are parsed from
        pypdf's layout-mode text, splitting label and value columns.
      - The Scheme Summary Document is a numbered list of known field labels.
  * ``pdf_factsheet`` — the AMC's monthly factsheet (all schemes, 100+ pages).
    Only the pages of our 4 schemes are parsed (located through the contents
    page, verified against each page's heading), and every section carries a
    per-section ``scheme`` override.

Product policy: NO performance data. Returns/CAGR tables, SIP performance,
holdings, sector/market-cap splits, risk ratios (Sharpe/Beta/SD), portfolio
turnover and IDCW history are never extracted, and a final sentence-level
filter drops anything that still looks like a performance figure.

Everything here is heuristic and defensive: a field that cannot be found is
skipped, never guessed.
"""
from __future__ import annotations

import io
import logging
import re
import unicodedata
from collections import Counter
from typing import Optional

from pypdf import PdfReader

from src.models import Section

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Scheme names
# ---------------------------------------------------------------------------
# Canonical name -> normalised aliases (current and former names). Matching is
# exact on the normalised string, so "HDFC Large and Mid Cap Fund" never matches
# "HDFC Large Cap Fund".
SCHEME_NAMES: dict[str, tuple[str, ...]] = {
    "HDFC Large Cap Fund": ("hdfc large cap fund", "hdfc top 100 fund", "hdfc top 200 fund"),
    "HDFC Flexi Cap Fund": ("hdfc flexi cap fund", "hdfc equity fund"),
    "HDFC ELSS Tax Saver Fund": ("hdfc elss tax saver fund", "hdfc elss tax saver",
                                 "hdfc taxsaver", "hdfc tax saver", "hdfc tax saver fund"),
    "HDFC Mid Cap Fund": ("hdfc mid cap fund", "hdfc mid cap opportunities fund"),
}

_DATE = r"[A-Z][a-z]+\.?\s*\d{1,2}\s*,\s*\d{4}"
_RISK_LEVEL = r"(?:low to moderate|moderately high|very high|moderate|high|low)"


def _norm_name(name: str) -> str:
    s = unicodedata.normalize("NFKC", name).lower()
    s = s.replace("&", " and ").replace("-", " ").replace("–", " ")
    s = re.sub(r"[()\"'’.,:]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def match_scheme(name: str) -> Optional[str]:
    """Canonical scheme name for a scheme title as printed in a PDF, else None."""
    norm = _norm_name(name)
    for canonical, aliases in SCHEME_NAMES.items():
        if norm in aliases:
            return canonical
    return None


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------
def _nfkc(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return text.replace(" ", " ").replace("​", "")


def _flat(text: str) -> str:
    """Collapse PDF line wraps into one clean line of text."""
    text = _nfkc(text)
    # A hyphen at a line end is kept (switch-\nin -> switch-in; statutory-\ndisclosure).
    text = re.sub(r"(\w)-\s*\n\s*(?=\w)", r"\1-", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r" +([,.;:)])", r"\1", text)
    text = re.sub(r"\( +", "(", text)
    text = re.sub(r"\b([A-Z][a-z]+\.? \d{1,2}),(\d{4})\b", r"\1, \2", text)  # "March 31,1996"
    return text.strip()


def _lc_article(text: str) -> str:
    """'An open ended ...' -> 'an open ended ...' so it reads inside a sentence."""
    return text[0].lower() + text[1:] if re.match(r"(?:An?|The)\s", text) else text


def _smart_title(text: str) -> str:
    """'ELSS - TAX SAVER FUND' -> 'ELSS - Tax Saver Fund' (keeps known acronyms)."""
    keep = {"ELSS", "TRI", "NIFTY", "IDCW", "FOF", "ETF", "MNC", "PSU", "HDFC"}
    return " ".join(w if w.upper() in keep and w.isupper() else w.capitalize() for w in text.split())


def _sentence(text: str) -> str:
    text = _flat(text).strip()
    if text and text[-1] not in ".!?":
        text += "."
    return text


def _between(text: str, start: str, ends: list[str], flags: int = re.I | re.S) -> Optional[str]:
    """Text after regex `start` up to the first regex in `ends` (or the end)."""
    m = re.search(start, text, flags)
    if not m:
        return None
    rest = text[m.end():]
    cut = len(rest)
    for end in ends:
        e = re.search(end, rest, flags)
        if e and e.start() < cut:
            cut = e.start()
    return rest[:cut]


# Anything that looks like performance / portfolio data. Sentences matching
# this are dropped from every section as a last line of defence.
_PERF = re.compile(
    r"CAGR|compounded annuali[sz]ed|since inception returns?|absolute returns?"
    r"|\bsharpe\b|standard deviation|\bbeta\b|information ratio|portfolio turnover"
    r"|top 10 holdings|idcw history|10,000 invested|value of (?:₹|rs\.?)\s*10,000"
    r"|returns?\s*\(?%|\d+(?:\.\d+)?\s*%\s*(?:CAGR|returns?)"
    r"|returns?\s+(?:of|for|since|over)\b[^.]{0,60}?-?\d+(?:\.\d+)?\s*%",
    re.I,
)


def _sanitize(text: str) -> str:
    lines = []
    for line in text.split("\n"):
        parts = re.split(r"(?<=[.;])\s+(?=[A-Z(•\d])", line)
        kept = [p for p in parts if not _PERF.search(p)]
        if kept:
            lines.append(" ".join(kept))
    return "\n".join(lines).strip()


def _add(sections: list[Section], heading: str, text: Optional[str],
         scheme: Optional[str] = None) -> None:
    if not text:
        return
    text = _sanitize(_nfkc(text).strip())
    if len(re.sub(r"\W", "", text)) < 3:
        return
    if any(s.heading == heading for s in sections):  # keep chunk ids unique
        return
    sections.append(Section(heading=heading, text=text, scheme=scheme))


def _read_pages(reader: PdfReader, indices, layout: bool = False) -> dict[int, str]:
    """Extract text for the given page indices; a failing page yields ''."""
    out: dict[int, str] = {}
    logger = logging.getLogger("pypdf")
    old_level = logger.level
    logger.setLevel(logging.ERROR)  # silence "Rotated text discovered" etc.
    try:
        for i in indices:
            try:
                page = reader.pages[i]
                text = (page.extract_text(extraction_mode="layout") if layout
                        else page.extract_text())
            except Exception:  # noqa: BLE001 — degrade gracefully per page
                text = ""
            out[i] = _nfkc(text or "")
    finally:
        logger.setLevel(old_level)
    return out


def _strip_repeated(pages: list[str]) -> list[str]:
    """Drop running headers/footers (lines repeated on many pages) and page numbers."""
    def key(line: str) -> str:
        return re.sub(r"[\d\s]+", "", line).lower()

    counts: Counter = Counter()
    for page in pages:
        counts.update({key(l) for l in page.split("\n") if key(l)})
    threshold = max(3, len(pages) // 3)
    cleaned = []
    for page in pages:
        kept = []
        for line in page.split("\n"):
            k = key(line)
            if not line.strip() or re.fullmatch(r"\d{1,3}", line.strip()):
                continue  # blank line or bare page number
            if counts[k] >= threshold and len(k) < 100:
                continue
            kept.append(line.rstrip())
        cleaned.append("\n".join(kept))
    return cleaned


def _title_case_risk(level: str) -> str:
    return " ".join(w if w == "to" else w.capitalize() for w in level.lower().split())


# ---------------------------------------------------------------------------
# Key Information Memorandum (KIM)
# ---------------------------------------------------------------------------
# (field key, regex matched at the start of a field label). Order matters only
# for readability; labels are mutually exclusive.
KIM_LABELS: list[tuple[str, str]] = [
    ("name", r"name of (?:the )?scheme"),
    ("type", r"type of (?:the )?scheme"),
    ("category", r"category of (?:the )?scheme"),
    ("sebi_code", r"sebi scheme code"),
    ("objective", r"investment objective"),
    ("asset_allocation", r"asset allocation"),
    ("strategy", r"investment strategy"),
    ("risk_profile", r"risk profile"),
    ("plans", r"plans?\s*/\s*options?"),
    ("applicable_nav", r"applicable nav"),
    ("min_app", r"minimum application amount"),
    ("redemption", r"d[ei]spatch of redemption"),
    ("benchmark", r"benchmark index"),
    ("idcw_policy", r"(?:dividend\s*/\s*)?idcw policy"),
    ("fund_manager", r"name of the fund manager"),
    ("trustee", r"name of the trustee"),
    ("performance", r"performance of the scheme"),
    ("additional", r"additional scheme related"),
    ("expenses", r"expenses of the scheme"),
    ("recurring", r"\(ii\)\s*recurring expenses"),
    ("tax", r"tax treatment"),
    ("nav_pub", r"daily net asset value"),
    ("grievance", r"for investor grievances"),
    ("unitholder", r"unit ?holder.?s information"),
]
_KIM_LABEL_RES = [(k, re.compile(p, re.I)) for k, p in KIM_LABELS]


def _kim_label(text: str) -> Optional[str]:
    text = text.strip()
    for key, rx in _KIM_LABEL_RES:
        if rx.match(text):
            return key
    return None


def _kim_rows_numbered(lines: list[str]) -> list[dict]:
    """Rows of a KIM with numbered headings ("13. Benchmark Index").

    Only headings whose title is a known KIM label and whose number increases
    are accepted, so numbered lists inside a field (e.g. the "1. Securities
    Lending ... 12. Mutual Fund Units" exposure table) do not start new rows.
    A "1. Name of Scheme" heading starts a new scheme block.
    """
    rows: list[dict] = []
    last = 0
    for line in lines:
        m = re.match(r"^\s*(\d{1,2})\.\s+(\S.*)$", line)
        if m:
            num, title = int(m.group(1)), m.group(2).strip()
            key = _kim_label(title)
            if key and (num > last or (num == 1 and key == "name")):
                rows.append({"key": key, "label": title, "body": []})
                last = num
                continue
        if rows:
            rows[-1]["body"].append(line)
    return rows


def _kim_rows_layout(lines: list[str]) -> list[dict]:
    """Rows of a KIM laid out as a two-column "Label | Details" table.

    Works on pypdf layout-mode lines: a row starts where a line begins with a
    known label; the label column ends at the first wide gap. Following lines
    are split at the value column of the current row (left = label
    continuation, right = value).
    """
    rows: list[dict] = []
    value_col = 0
    for line in lines:
        stripped = line.lstrip()
        if not stripped:
            continue
        start = len(line) - len(stripped)
        parts = re.split(r"\s{3,}", stripped, maxsplit=1)
        key = _kim_label(parts[0])
        if key and (not rows or start < value_col - 4 or start < 12):
            gap = re.search(r"\s{3,}", stripped)
            value = parts[1] if len(parts) > 1 else ""
            value_col = start + gap.end() if gap else start + 30
            rows.append({"key": key, "label": parts[0].strip(), "body": [value] if value else []})
            continue
        if not rows:
            continue
        row = rows[-1]
        if start < value_col - 4 and len(parts) > 1:
            row["label"] += " " + parts[0].strip()
            row["body"].append(parts[1])
        elif start < value_col - 4:
            row["label"] += " " + stripped.strip()
        else:
            row["body"].append(stripped)
    return rows


def _pick_block(rows: list[dict], scheme: str) -> dict[str, dict]:
    """Split rows into per-scheme blocks and return the block for `scheme`."""
    blocks: list[list[dict]] = []
    for row in rows:
        if row["key"] == "name" or not blocks:
            blocks.append([])
        blocks[-1].append(row)
    chosen = blocks[0] if blocks else []
    for block in blocks:
        name_row = next((r for r in block if r["key"] == "name"), None)
        if name_row:
            name = " ".join([*name_row["body"]]).strip() or name_row["label"]
            if match_scheme(name.split("\n")[0]) == scheme or match_scheme(_flat(name)) == scheme:
                chosen = block
                break
    fields: dict[str, dict] = {}
    for row in chosen:
        fields.setdefault(row["key"], {"label": row["label"], "body": "\n".join(row["body"])})
    return fields


def _kim_asset_allocation(text: str) -> Optional[str]:
    flat = _flat(text)
    m = re.search(r"Maximum", flat)
    if not m:
        return None
    flat = flat[m.end():]
    cut = re.search(r"\**\s*Investment universe|As per clause|Indicative Table|Investment universe", flat)
    if cut:
        flat = flat[:cut.start()]
    rows = re.findall(r"([A-Za-z][A-Za-z ,()/&'’\-*]*?)\s+(\d{1,3})\s+(\d{1,3})(?=\s|$)", flat)
    parts = [f"{name.strip(' *')}: {lo}% to {hi}%" for name, lo, hi in rows]
    return "; ".join(parts) if parts else None


def _kim_fund_managers(label: str, body: str) -> Optional[tuple[str, Optional[str]]]:
    combined = _flat(label + "\n" + body)
    as_on = re.search(rf"\(As on ({_DATE})\)", combined)
    lines = []
    for line in body.split("\n"):
        line = _flat(line)
        line = re.sub(rf"\(?As on {_DATE}\)?", "", line).strip()
        if not re.search(r"[A-Za-z]", line) or re.fullmatch(r"\d{4}\)?", line):
            continue
        if re.search(r"year|month|tenure|\bM[rs]s?\.", line, re.I):
            # "Rahul Baijal 2 Years,8 Months" -> "Rahul Baijal (2 Years, 8 Months)"
            m = re.match(r"^(?!M[rs]s?\.)([A-Z][\w.]*(?:\s+[A-Z][\w.]*)+)\s+(\d.*)$", line)
            if m:
                line = f"{m.group(1)} ({re.sub(r',(?=\S)', ', ', m.group(2).strip())})"
            lines.append(line)
    if not lines:
        return None
    date = as_on.group(1) if as_on else None
    return "; ".join(lines), date


def _kim_min_amounts(text: str) -> list[str]:
    flat = _flat(text)
    amounts = re.findall(
        r"Rs\.?\s*[\d,]+(?:/-)?\s+and\s+(?:any amount|in multiples of R[se]\.?\s*[\d,]+(?:/-)?)"
        r"(?:\s+thereafter)?", flat)
    out = []
    for a in amounts:
        a = re.sub(r"\s+", " ", a).strip()
        if not a.endswith("thereafter"):
            a += " thereafter"
        out.append(a)
    return out


def _kim_cutoff_bullets(text: str) -> tuple[list[str], list[str]]:
    flat = _flat(text)
    split = re.search(r"C\]\s*For Redemption", flat)
    purchase_part, redemption_part = (flat[:split.start()], flat[split.end():]) if split else (flat, "")
    a = re.search(r"A\]\s*For Purchase", purchase_part)
    if a:
        purchase_part = purchase_part[a.end():]
    b = re.search(r"B\]\s*For Switch", purchase_part)
    if b:
        purchase_part = purchase_part[:b.start()]

    def bullets(part: str) -> list[str]:
        out = []
        for item in re.split(r"[●•]", part):
            item = item.strip(" -")
            if not re.search(r"\d(?:\.\d+)?\s*p\.m\.", item):
                continue
            end = re.search(r"shall be\s+applicable", item)  # drop trailing unrelated text
            out.append(_sentence(item[:end.end()] if end else item))
        return out

    return bullets(purchase_part), bullets(redemption_part)


def _extract_kim(reader: PdfReader, entry: dict) -> list[Section]:
    scheme = entry["scheme"]
    n = len(reader.pages)
    plain_pages = _read_pages(reader, range(n))
    plain = "\n".join(plain_pages[i] for i in range(n))
    plain_flat = _flat(plain)

    date_m = re.search(rf"Key Information Memorandum (?:\(KIM\) )?is dated ({_DATE})", plain_flat, re.I)
    kim_date = date_m.group(1) if date_m else None
    src = (f"the Key Information Memorandum dated {kim_date}" if kim_date
           else "the Key Information Memorandum")
    pre = f"As per {src}"

    if re.search(r"^\s*1\.\s+Name of (?:the )?Scheme", plain, re.I | re.M):
        pages = _strip_repeated([plain_pages[i] for i in range(n)])
        rows = _kim_rows_numbered("\n".join(pages).split("\n"))
    else:
        layout_pages = _read_pages(reader, range(n), layout=True)
        pages = _strip_repeated([layout_pages[i] for i in range(n)])
        rows = _kim_rows_layout("\n".join(pages).split("\n"))
    f = _pick_block(rows, scheme)

    def body(key: str) -> str:
        return f.get(key, {}).get("body", "")

    s: list[Section] = []

    # About this document
    name_in_doc = _flat(body("name").split("\n")[0]) if body("name") else None
    formerly = re.search(r"\(Formerly known as ([^)]+)\)", plain_flat, re.I)
    amc = re.search(r"Name of Asset Management Company(?: \(AMC\))?\s*:\s*(.+?Limited)", plain_flat)
    trustee = re.search(r"Name of Trustee Company\s*:\s*(.+?Limited)", plain_flat)
    about = [f"This is {src} for {scheme}"
             + (f" (named \"{name_in_doc}\" in the document)" if name_in_doc and name_in_doc != scheme else "")
             + "."]
    if formerly:
        about.append(f"{scheme} was formerly known as {formerly.group(1).strip()}.")
    if amc or trustee:
        about.append("Mutual fund: HDFC Mutual Fund"
                     + (f"; asset management company: {amc.group(1)}" if amc else "")
                     + (f"; trustee company: {trustee.group(1)}" if trustee else "") + ".")
    about.append("A KIM sets forth the information a prospective investor ought to know before investing; "
                 "for further details investors should refer to the Scheme Information Document (SID) "
                 "and Statement of Additional Information (SAI).")
    _add(s, "About this document", " ".join(about))

    # Scheme type and category
    typ, cat, code = _flat(body("type")), _flat(body("category")), _flat(body("sebi_code"))
    if typ or cat:
        parts = []
        if typ:
            parts.append(f"{pre}, {scheme} is {_lc_article(typ)}".rstrip(".") + ".")
        if cat:
            parts.append(f"SEBI scheme category: {cat.rstrip('.')}.")
        if code:
            parts.append(f"SEBI scheme code: {code.rstrip('.')}.")
        _add(s, "Scheme type and category", " ".join(parts))

    if body("objective"):
        _add(s, "Investment objective",
             f"{pre}, the investment objective of {scheme} is: {_sentence(body('objective'))}")

    alloc = _kim_asset_allocation(body("asset_allocation"))
    if alloc:
        _add(s, "Asset allocation",
             f"{pre}, the indicative asset allocation of {scheme} (% of total assets, minimum to maximum) "
             f"is: {alloc}.")

    if body("strategy"):
        strategy = _flat(body("strategy"))
        strategy = re.split(r"For detailed derivative strategies", strategy)[0].strip()
        _add(s, "Investment strategy", f"{pre}, investment strategy of {scheme}: {_sentence(strategy)}")

    if body("plans"):
        # Layout tables put "• Regular Plan   • Growth Option" on one line: plan | option.
        plan_names, option_names, other = [], [], []
        for line in body("plans").split("\n"):
            cells = [c.strip() for c in line.split("•") if c.strip()]
            if line.strip().startswith("•") and len(cells) == 2:
                plan_names.append(cells[0])
                option_names.append(cells[1])
            elif not re.fullmatch(r"Plans\s+Options under each Plan", _flat(line), re.I):
                other.append(line)
        plans = _flat("\n".join(other))
        plans = re.split(r"For detailed disclosure on default", plans)[0]
        plans = plans.replace("➢", "").replace("•", ";").replace(" ;", ";")
        plans = re.sub(r":\s*;", ":", plans)
        if plan_names:
            plans = (f"Plans: {', '.join(plan_names)}. Options under each plan: {', '.join(option_names)}. "
                     + plans)
        _add(s, "Plans and options", f"{pre}, plans and options of {scheme}: {_sentence(plans)}")

    if body("applicable_nav"):
        purchase, redemption = _kim_cutoff_bullets(body("applicable_nav"))
        if purchase:
            _add(s, "Applicable NAV for purchases (cut-off time)",
                 f"{pre}, for purchases (including switch-in) of any amount in {scheme}: "
                 + " ".join(purchase))
        if redemption:
            _add(s, "Applicable NAV for redemptions (cut-off time)",
                 f"{pre}, for redemptions (including switch-out) from {scheme}: " + " ".join(redemption))

    amounts = _kim_min_amounts(body("min_app"))
    if amounts:
        parts = [f"{pre}, the minimum application amount (purchase, including switch-in) for {scheme} is "
                 f"{amounts[0]}."]
        if len(amounts) > 1:
            parts.append(f"The minimum additional purchase amount (including switch-in) is {amounts[1]}.")
        if len(amounts) > 2:
            parts.append(f"The minimum redemption amount (including switch-out) is {amounts[2]}.")
        if re.search(r"no minimum redemption criterion for Unit based redemption", _flat(body("min_app")), re.I):
            parts.append("There is no minimum redemption criterion for unit-based redemption.")
        _add(s, "Minimum investment (lump sum and additional purchase)", " ".join(parts))

    if body("redemption"):
        _add(s, "Redemption proceeds (dispatch timeline)",
             f"{pre}, redemption proceeds of {scheme} are dispatched: {_sentence(body('redemption'))}")

    if body("benchmark"):
        bm = _flat(body("benchmark")).rstrip(".")
        _add(s, "Benchmark", f"{pre}, the benchmark index of {scheme} is {bm}.")

    if "fund_manager" in f:
        fm = _kim_fund_managers(f["fund_manager"]["label"], body("fund_manager"))
        if fm:
            names, as_on = fm
            _add(s, "Fund manager",
                 f"{pre}, the fund manager(s) of {scheme} and their tenure managing the scheme"
                 + (f" (as on {as_on})" if as_on else "") + f" are: {names}.")

    # Load structure
    expenses = body("expenses")
    if expenses:
        load = _flat(re.split(r"\n\s*2\.\s*Recurring Expenses", expenses)[0])
        m = re.search(r"Exit Load\s*:\s*(.*)", load, re.I)
        if m:
            rest = m.group(1)
            core_end = re.search(r"\(i\)\s|No exit load shall be levied for switch|The Trustee reserves", rest, re.I)
            core = rest[:core_end.start()] if core_end else rest
            core = core.replace("'-", "").replace("•", " ").strip(" -")
            core = re.sub(r"\s+", " ", core).strip()
            if re.fullmatch(r"nil\.?", core, re.I):
                text = f"{pre}, the exit load of {scheme} is Nil (no exit load is charged)."
            else:
                text = f"{pre}, the exit load of {scheme} is as follows: {_sentence(core)}"
            _add(s, "Exit load", text)
            notes = rest[core_end.start():] if core_end else ""
            notes = re.sub(r"\s+", " ", notes.replace("'-", "")).strip()
            if notes:
                _add(s, "Load structure conditions",
                     f"{pre}, other load structure conditions for {scheme}: {_sentence(notes)}")

    recurring = body("recurring") or (re.split(r"\n\s*2\.\s*Recurring Expenses", expenses, maxsplit=1)[1]
                                      if re.search(r"\n\s*2\.\s*Recurring Expenses", expenses) else "")
    if recurring:
        flat = _flat(recurring)
        ter = re.search(
            rf"Actual expenses\s*(\([^)]*\))?\s*for the previous financial year ended ({_DATE})\s*"
            r"\((Un)?audited\)\s*:?.*?Regular Plan\s*:\s*([\d.]+\s*%)\s*p\.?\s*a\.?.*?"
            r"Direct Plan\s*:\s*([\d.]+\s*%)", flat, re.I | re.S)
        if ter:
            incl = ter.group(1).strip("()") if ter.group(1) else None
            audited = "unaudited" if ter.group(3) else "audited"
            text = (f"{pre}, the actual total expense ratio (TER) of {scheme} for the previous financial "
                    f"year ended {ter.group(2)} ({audited}"
                    + (f", {incl}" if incl else "") + f") was {ter.group(4).replace(' ', '')} p.a. "
                    f"for the Regular Plan and {ter.group(5).replace(' ', '')} p.a. for the Direct Plan.")
            link = re.search(r"Total Expense Ratio \(TER\)\s*-\s*(https?://\S+)", flat)
            text += (" For the actual current expenses being charged, investors should refer to the "
                     "website of the mutual fund" + (f": {link.group(1)}" if link else "") + ".")
            _add(s, "Expense ratio (TER)", text)
        slabs = re.findall(r"On (?:the first|the next|balance of the assets)[^•]*?(?:p\.a\.|thereof\.)", flat)
        if slabs:
            _add(s, "Maximum expense ratio limits",
                 f"{pre}, the maximum total expense ratio (TER) chargeable to {scheme} under Regulation "
                 f"52(6) of SEBI (MF) Regulations (% p.a. of daily net assets): " + " ".join(slabs))

    # Riskometer (only when the level is printed as text, not as an image)
    risk = re.search(r"Investors understand that their principal will be at\s+(" + _RISK_LEVEL + r")\s+risk",
                     plain_flat, re.I)
    if risk:
        as_on = re.search(rf"#\s*As on ({_DATE})", plain_flat)
        _add(s, "Riskometer (risk level)",
             f"{pre}, the scheme riskometer of {scheme}"
             + (f" (as on {as_on.group(1)})" if as_on else "")
             + f" shows {_title_case_risk(risk.group(1))} risk: investors understand that their principal "
               f"will be at {risk.group(1).lower()} risk.")

    # Lock-in (ELSS)
    lock_parts = []
    if typ and re.search(r"lock[\s-]*in", typ, re.I):
        lock_parts.append(f"{pre}, {scheme} is {_lc_article(typ)}".rstrip(".") + ".")
    lock_sentence = re.search(r"Units of the Scheme[^.]*?cannot be [^.]*?until completion of[^.]*?"
                              r"date of allotment[^.]*?Units", plain_flat, re.I)
    if lock_sentence:
        lock_parts.append(_sentence(lock_sentence.group(0)))
    if lock_parts:
        _add(s, "Lock-in period", " ".join(lock_parts))

    if body("tax"):
        tax = _sentence(body("tax"))
        text = f"{pre}, on tax treatment for investors (unit holders) of {scheme}: {tax}"
        if typ and re.search(r"tax benefit", typ, re.I):
            text += f" The scheme type is stated as: \"{typ.rstrip('.')}\"."
        _add(s, "Tax treatment", text)

    if body("nav_pub"):
        _add(s, "NAV disclosure",
             f"{pre}, NAV publication for {scheme}: {_sentence(body('nav_pub'))}")

    unit = _flat(body("unitholder"))
    stmt = _between(unit, r"Account Statements\s*:?", [r"For further details, refer SAI", r"Periodic Disclosures",
                                                       r"PERIODIC DISCLOSURES"])
    if stmt:
        items = re.split(r"\s(?=\d\.\s+(?:The|A|Half))", " " + stmt.strip())
        items = [i.strip() for i in items if i.strip()]
        items.sort(key=lambda i: int(i[0]) if i[:1].isdigit() else 99)  # layout text may be out of order
        _add(s, "Account statements",
             f"{pre}, account statements for investors in {scheme}: " + " ".join(items))

    if body("grievance"):
        # Two side-by-side columns (AMC contact | RTA address): read left column, then right.
        left, right = [], []
        for line in body("grievance").split("\n"):
            cells = re.split(r"\s{3,}", line.strip(), maxsplit=1)
            left.append(cells[0])
            if len(cells) > 1:
                right.append(cells[1])
        g = _flat("\n".join(left + right))
        g = re.split(r"Unit Holder.?s Information", g, flags=re.I)[0]
        _add(s, "Investor grievances and contact", f"{pre}, for investor grievances ({scheme}): {_sentence(g)}")

    return s


# ---------------------------------------------------------------------------
# Scheme Summary Document (AMFI format)
# ---------------------------------------------------------------------------
SUMMARY_LABELS: list[tuple[str, str]] = [
    ("fund_name", r"Fund Name"),
    ("options", r"Option Names \(Regular & Direct\)"),
    ("fund_type", r"Fund Type"),
    ("risk_launch", r"Riskometer \(At the time of Launch\)"),
    ("risk_now", r"Riskometer \(as on Date\)"),
    ("category", r"Category as Per SEBI Categorization Circular"),
    ("prc", r"Potential Risk Class \(as on date\)"),
    ("objective", r"Description, Objective of the scheme"),
    ("asset_allocation", r"Stated Asset Allocation"),
    ("face_value", r"Face Value"),
    ("nfo_open", r"NFO Open Date"),
    ("nfo_close", r"NFO Close date"),
    ("allotment", r"Allotment Date"),
    ("reopen", r"Reopen Date"),
    ("maturity", r"Maturity Date \(For closed-end funds\)"),
    ("benchmark1", r"Benchmark \(Tier 1\)"),
    ("benchmark2", r"Benchmark \(Tier 2\)"),
    ("fm_type", r"Fund Manager Type \(Primary/Comanage/Description\)"),
    ("fm_from", r"Fund Manager From Date"),
    ("fm_name", r"Fund Manager Name"),
    ("expense", r"Annual Expense \(Stated maximum\)"),
    ("exit_load", r"Exit Load \(if applicable\)"),
    ("custodian", r"Custodian"),
    ("auditor", r"Auditor"),
    ("rta_code", r"RTA Code \(To be phased out\)"),
    ("registrar", r"Registrar"),
    ("listing", r"Listing Details"),
    ("isin", r"ISINs"),
    ("amfi_codes", r"AMFI Codes \(To be phased out\)"),
    ("sebi_codes", r"SEBI Codes"),
    ("min_app_mult", r"Minimum Application Amount in multiples of Rs\.?"),
    ("min_app", r"Minimum Application Amount"),
    ("min_add_mult", r"Minimum Additional Amount in multiples of Rs\.?"),
    ("min_add", r"Minimum Additional Amount"),
    ("min_red_units", r"Minimum Redemption Amount in Units"),
    ("min_red", r"Minimum Redemption Amount in Rs\.?"),
    ("min_bal_units", r"Minimum Balance Amount in Units \(if applicable\)"),
    ("min_bal", r"Minimum Balance Amount \(if applicable\)"),
    ("max_inv", r"Max Investment Amount"),
    ("min_switch_units", r"Minimum Switch Units"),
    ("min_switch", r"Minimum Switch Amount \(if applicable\)"),
    ("switch_mult_units", r"Switch Multiple Units \(if applicable\)"),
    ("switch_mult", r"Switch Multiple Amount \(if applicable\)"),
    ("max_switch_units", r"Max Switch Units \(if applicable\)"),
    ("max_switch", r"Max Switch Amount"),
    ("swing", r"Swing Pricing \(if applicable\)"),
    ("side_pocket", r"Side-pocketing \(if applicable\)"),
    ("sip_freq", r"SIP SWP & STP Details: Frequency"),
    ("sip_min", r"SIP SWP & STP Details: Minimum amount"),
    ("sip_mult", r"SIP SWP & STP Details: In multiple of"),
    ("sip_inst", r"SIP SWP & STP Details: Minimum Instalments"),
    ("sip_dates", r"SIP SWP & STP Details: Dates"),
    ("sip_max", r"SIP SWP & STP Details: Maximum Amount \(if any\)"),
]


def _summary_fields(text: str) -> dict[str, str]:
    rows: list[list[str]] = []
    expected = 1
    for line in text.split("\n"):
        line = re.sub(r"^Page \d+\s*(?:Fields SCHEME SUMMARY DOCUMENT)?", "", line.strip()).strip()
        if not line or re.fullmatch(r"Fields SCHEME SUMMARY DOCUMENT", line, re.I):
            continue
        m = re.match(r"^(\d{1,2})\s+(\S.*)$", line)
        if m and int(m.group(1)) == expected:
            rows.append([m.group(2)])
            expected += 1
        elif rows:
            rows[-1].append(line)
    fields: dict[str, str] = {}
    for row in rows:
        joined = _flat("\n".join(row))
        for key, pattern in SUMMARY_LABELS:
            m = re.match(pattern + r"\s*:?\s*", joined, re.I)
            if m:
                fields.setdefault(key, joined[m.end():].strip())
                break
    return fields


def _usable(value: Optional[str]) -> bool:
    return bool(value) and not re.fullmatch(r"(?:not (?:available|applicable)|n\.?a\.?)\.?", value.strip(), re.I)


def _extract_summary(reader: PdfReader, entry: dict) -> list[Section]:
    scheme = entry["scheme"]
    pages = _read_pages(reader, range(len(reader.pages)))
    fields = _summary_fields("\n".join(pages[i] for i in sorted(pages)))
    period = re.search(r"\(([^()]*\d{4})\)\s*$", entry.get("title", ""))
    src = "the Scheme Summary Document" + (f" ({period.group(1)})" if period else "")
    pre = f"As per {src}"
    g = fields.get
    s: list[Section] = []

    name = g("fund_name")
    if name and match_scheme(name) not in (None, scheme):
        return s  # a summary document for a different scheme: nothing usable

    about = [f"This is {src} for {scheme}, in the AMFI scheme summary format."]
    for key, label in (("custodian", "Custodian"), ("auditor", "Auditor"),
                       ("registrar", "Registrar (RTA)"), ("rta_code", "RTA code"),
                       ("sebi_codes", "SEBI scheme code")):
        if _usable(g(key)):
            about.append(f"{label}: {g(key).rstrip('.')}.")
    _add(s, "About this document", " ".join(about))

    parts = []
    if _usable(g("fund_type")):
        parts.append(f"{pre}, {scheme} is {_lc_article(g('fund_type')).rstrip('.')}.")
    if _usable(g("category")):
        parts.append(f"SEBI category: {g('category').rstrip('.')}.")
    if _usable(g("prc")):
        parts.append(f"Potential risk class: {g('prc').rstrip('.')}.")
    _add(s, "Scheme type and category", " ".join(parts))

    if _usable(g("risk_now")):
        _add(s, "Riskometer (risk level)",
             f"{pre}, the current riskometer of {scheme} (as on date) is: {g('risk_now').rstrip('.')}.")

    if _usable(g("objective")):
        _add(s, "Investment objective", f"{pre}, the objective of {scheme} is: {_sentence(g('objective'))}")

    if _usable(g("asset_allocation")):
        _add(s, "Asset allocation",
             f"{pre}, the stated asset allocation of {scheme} is: {_sentence(g('asset_allocation'))}")

    dates = []
    if _usable(g("allotment")):
        dates.append(f"{pre}, the allotment (inception) date of {scheme} is {g('allotment').rstrip('.')}.")
    if _usable(g("nfo_open")) and _usable(g("nfo_close")):
        dates.append(f"The NFO was open from {g('nfo_open').rstrip('.')} to {g('nfo_close').rstrip('.')}.")
    if _usable(g("face_value")):
        dates.append(f"Face value: {g('face_value').rstrip('.')}.")
    _add(s, "Inception (allotment) date", " ".join(dates))

    bm = [f"{pre}, the benchmark of {scheme} is {g('benchmark1').rstrip('.')} (Tier 1)."] \
        if _usable(g("benchmark1")) else []
    if bm and _usable(g("benchmark2")):
        bm.append(f"Tier 2 benchmark: {g('benchmark2').rstrip('.')}.")
    _add(s, "Benchmark", " ".join(bm))

    if _usable(g("fm_name")):
        def by_fm(value: Optional[str]) -> dict[str, str]:
            out = {}
            for m in re.finditer(r"FM\s*(\d+)\s*-\s*(.+?)(?=\s*,?\s*FM\s*\d+\s*-|$)", value or ""):
                out[m.group(1)] = m.group(2).strip(" ,")
            return out
        names, types, since = by_fm(g("fm_name")), by_fm(g("fm_type")), by_fm(g("fm_from"))
        if names:
            people = []
            for k in sorted(names, key=int):
                extra = [x for x in (types.get(k), since.get(k)) if x]
                people.append(names[k] + (f" ({'; '.join(extra).replace('Managing Since', 'managing since')})"
                                          if extra else ""))
            text = f"{pre}, the fund managers of {scheme} are: " + " and ".join(people) + "."
        else:
            text = f"{pre}, the fund manager(s) of {scheme}: {g('fm_name').rstrip('.')}."
        _add(s, "Fund manager", text)

    if _usable(g("expense")):
        exp = g("expense")
        m = re.search(r"Regular\s*([\d.]+)\s*%?\s*,?\s*Direct\s*([\d.]+)", exp, re.I)
        if m:
            text = (f"{pre}, the annual expense (total expense ratio, TER — stated maximum) of {scheme} is "
                    f"{m.group(1)}% for the Regular Plan and {m.group(2)}% for the Direct Plan.")
        else:
            text = f"{pre}, the annual expense (TER, stated maximum) of {scheme}: {exp.rstrip('.')}."
        _add(s, "Expense ratio (TER)", text)

    if _usable(g("exit_load")):
        _add(s, "Exit load", f"{pre}, the exit load of {scheme} is as follows: {_sentence(g('exit_load'))}")

    mins = []
    if _usable(g("min_app")):
        mins.append(f"{pre}, the minimum application (lump sum) amount for {scheme} is {g('min_app').rstrip('.')}"
                    + (f", in multiples of: {g('min_app_mult').rstrip('.')}" if _usable(g("min_app_mult")) else "")
                    + ".")
    if _usable(g("min_add")):
        mins.append(f"The minimum additional purchase amount is {g('min_add').rstrip('.')}"
                    + (f", in multiples of: {g('min_add_mult').rstrip('.')}" if _usable(g("min_add_mult")) else "")
                    + ".")
    if _usable(g("min_red")):
        mins.append(f"The minimum redemption amount is {g('min_red').rstrip('.').replace('and and', 'and')}.")
    if _usable(g("min_bal")):
        mins.append(f"Minimum balance: {g('min_bal').rstrip('.')}.")
    _add(s, "Minimum investment (lump sum and additional purchase)", " ".join(mins))

    if _usable(g("sip_min")):
        sip = re.split(r"\bFor SWAP\b", g("sip_min"))[0].strip()
        sip = re.sub(r"^For SIP\s*", "", sip).rstrip(" .")
        text = f"{pre}, the minimum SIP instalment amounts for {scheme} are: {sip}."
        if _usable(g("sip_mult")):
            mult = re.split(r";\s*For STP", g("sip_mult"))[0].strip().rstrip(".")
            text += f" Multiples: {mult}."
        if _usable(g("sip_freq")):
            freq = re.split(r"For Systematic Withdrawal", g("sip_freq"))[0]
            freq = re.sub(r"^For Systematic Invest\w* Plan \(SIP\)\s*", "", freq.strip()).rstrip(" .")
            text += f" SIP frequencies available: {freq}."
        _add(s, "Minimum SIP investment", text)

    sys_parts = []
    for key, label in (("sip_freq", "Frequencies"), ("sip_min", "Minimum amounts"),
                       ("sip_inst", "Minimum instalments"), ("sip_dates", "Dates")):
        if _usable(g(key)):
            sys_parts.append(f"{label}: {g(key).rstrip('.')}.")
    if sys_parts:
        _add(s, "SIP, SWP and STP details",
             f"{pre}, systematic investment (SIP), withdrawal (SWP/SWAP) and transfer (STP) details for "
             f"{scheme}. " + "\n".join(sys_parts))

    if _usable(g("options")):
        _add(s, "Plans and options", f"{pre}, plans and options of {scheme}: {_sentence(g('options'))}")

    return s


# ---------------------------------------------------------------------------
# Factsheet (all HDFC schemes; keep only our 4)
# ---------------------------------------------------------------------------
def _page_heading_scheme(text: str) -> Optional[str]:
    """Scheme of a factsheet scheme page, read from its heading lines."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for line in lines[:6]:
        if re.match(r"^\d+\s*\|", line) or re.fullmatch(r"[A-Za-z]+ \d{4}", line):
            continue
        if line.upper().startswith("HDFC"):
            return match_scheme(line)
    return None


def _factsheet_pages(reader: PdfReader, cache: dict[int, str]) -> dict[str, list[int]]:
    """Page indices per target scheme: via the contents page, verified, else full scan."""
    n = len(reader.pages)
    candidates: dict[str, list[int]] = {}
    for i in range(min(n, 12)):
        cache.update(_read_pages(reader, [i]) if i not in cache else {})
        for m in re.finditer(r"^\s*(HDFC[^\n]*?)\s*\.{3,}\s*(\d+)\s*(?:-\s*(\d+))?\s*$", cache[i], re.M):
            scheme = match_scheme(m.group(1))
            if scheme:
                first = int(m.group(2))
                last = int(m.group(3)) if m.group(3) else first
                candidates[scheme] = list(range(first - 1, min(last, n)))
        if len(candidates) == len(SCHEME_NAMES):
            break

    found: dict[str, list[int]] = {}
    for scheme, idxs in candidates.items():
        cache.update(_read_pages(reader, [i for i in idxs if i not in cache]))
        ok = [i for i in idxs if _page_heading_scheme(cache[i]) == scheme]
        if ok:
            found[scheme] = ok

    if len(found) < len(SCHEME_NAMES):  # contents page missing/mismatched: scan everything
        cache.update(_read_pages(reader, [i for i in range(n) if i not in cache]))
        found = {}
        for i in range(n):
            scheme = _page_heading_scheme(cache[i])
            if scheme:
                found.setdefault(scheme, []).append(i)
    return found


def _factsheet_scheme_sections(text: str, scheme: str, pre: str, s: list[Section]) -> None:
    flat = _flat(text)

    def add(heading: str, body: Optional[str]) -> None:
        _add(s, f"{heading} - {scheme}", body, scheme=scheme)

    # Name / type (incl. former name) and category
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    name_idx = next((i for i, l in enumerate(lines[:6]) if l.upper().startswith("HDFC")), None)
    name_in_doc = lines[name_idx] if name_idx is not None else scheme
    typ = _between(text, re.escape(name_in_doc), [r"CATEGORY OF SCHEME"]) if name_idx is not None else None
    cat = _between(flat, r"CATEGORY OF SCHEME", [r"Product Labelling", r"FUND DETAILS", r"\.\.\.\.Contd"])
    parts = []
    if name_in_doc and _norm_name(name_in_doc) != _norm_name(scheme):
        parts.append(f"In the factsheet, {scheme} appears as \"{name_in_doc}\".")
    erst_note = None
    if typ:
        typ = _flat(typ)
        erst = re.match(r"\((Erstwhile [^)]*)\)\s*", typ)
        if erst:
            typ = typ[erst.end():]
            m = re.match(rf"Erstwhile (.+?) scheme name changed w\.e\.f\.\s*({_DATE})", erst.group(1))
            erst_note = (f"Its erstwhile name was {m.group(1)} (scheme name changed w.e.f. {m.group(2)})."
                         if m else _sentence(erst.group(1)))
        if typ:
            parts.append(f"{pre}, {scheme} is {_lc_article(typ)}".rstrip(".") + ".")
    if erst_note:
        parts.append(erst_note)
    if cat:
        parts.append(f"Category of scheme: {_smart_title(cat.strip())}.")
    add("Scheme type and category", " ".join(parts))

    label = _between(flat, r"Product Labelling:?\s*\(This product is suitable for investors who are seeking\s*~?\)",
                     [r"~\s*Investors should consult"])
    if label:
        items = [i.strip() for i in label.split("•") if i.strip()]
        add("Product labelling (suitability)",
            f"{pre}, {scheme} is suitable for investors who are seeking: " + "; ".join(items) + ". "
            "Investors should consult their financial advisers if in doubt about whether the product "
            "is suitable for them.")

    inception = re.search(rf"Date Of Inception\s*/\s*Allotment\s*({_DATE})", flat, re.I)
    if inception:
        add("Inception (allotment) date",
            f"{pre}, the date of inception/allotment of {scheme} is {inception.group(1)}.")

    bm = _between(flat, r"#?\s*Benchmark Name", [r"\bNAV\b", r"Assets Under Management"])
    if bm and bm.strip():
        add("Benchmark", f"{pre}, the benchmark of {scheme} is {bm.strip().rstrip('.')}.")

    nav = re.search(rf"NAV\s*\(As On ({_DATE})\)", flat, re.I)
    if nav:
        navs = re.findall(r"((?:Regular|Direct) Plan - (?:Growth|IDCW) Option)\s+([\d,]+\.\d+)", flat)
        if navs:
            add("NAV", f"{pre}, the NAV per unit (₹) of {scheme} as on {nav.group(1).title()} was: "
                + "; ".join(f"{p} ₹{v}" for p, v in navs) + ".")

    aum = re.search(rf"Assets Under Management\s*\S?\s*As on ({_DATE})\s*Average for Month of ([A-Za-z]+,?\s*\d{{4}})"
                    r"\s*₹\s*([\d,]+\.\d+)\s*Cr\.?\s*₹\s*([\d,]+\.\d+)\s*Cr", flat, re.I)
    if aum:
        text = (f"{pre}, the assets under management (AUM, fund size) of {scheme} were ₹{aum.group(3)} crore "
                f"as on {aum.group(1)}, and the average AUM for the month of {aum.group(2)} was "
                f"₹{aum.group(4)} crore.")
        incl = re.search(r"€\s*(Includes investments made by the schemes of HDFC Mutual Fund aggregating to"
                         r"\s*₹\s*[\d,.]+\s*Crores)", flat)
        if incl:
            text += f" The AUM {incl.group(1)[0].lower() + incl.group(1)[1:]}."
        add("Fund size (AUM)", text)

    fm_block = _between(flat, r"Name Managing Since Total Exp", [r"MINIMUM INVESTMENT", r"LOAD STRUCTURE"])
    managers = []
    if fm_block:
        for m in re.finditer(rf"(.+?)\s+({_DATE})\s+(Over \d+ years)", fm_block):
            mname = m.group(1).strip(" ,")
            managers.append(f"{mname} (managing since {re.sub(r',(?=\S)', ', ', m.group(2))}; "
                            f"total experience: {m.group(3).lower()})")
    overseas = re.search(rf"Fund Manager for Overseas Investments:\s*(.+?)\s*\(since ({_DATE})\)"
                         r"\s*\(Total Experience:\s*([^)]+)\)", flat)
    if managers or overseas:
        text = f"{pre}, the fund manager(s) of {scheme}: " + "; ".join(managers) + "." if managers else \
            f"{pre}, fund manager details of {scheme}:"
        if overseas:
            text += (f" Fund manager for overseas investments: {overseas.group(1)} (since {overseas.group(2)}; "
                     f"total experience: {overseas.group(3).strip().lower()}).")
        add("Fund manager", text)

    lump = _between(flat, r"MINIMUM INVESTMENT\s*Lump sum Amount", [r"SIP Amount", r"LOAD STRUCTURE"])
    if lump and lump.strip():
        add("Minimum investment (lump sum)",
            f"{pre}, the minimum lump sum investment in {scheme} is {lump.strip().rstrip('.')}.")

    exit_load = _between(flat, r"EXIT LOAD\s*\$*", [r"LOCK-IN PERIOD", r"EXPENSE RATIO"])
    if exit_load and exit_load.strip():
        el = re.sub(r"\s+", " ", exit_load.replace("•", " ")).strip()
        if re.fullmatch(r"nil\.?", el, re.I):
            add("Exit load", f"{pre}, the exit load of {scheme} is Nil (no exit load is charged).")
        else:
            add("Exit load", f"{pre}, the exit load of {scheme} is as follows: {_sentence(el)}")

    lock = _between(flat, r"LOCK-IN PERIOD", [r"EXPENSE RATIO"])
    if lock and lock.strip():
        add("Lock-in period", f"{pre}, the lock-in period of {scheme} is {lock.strip().rstrip('.')}.")

    ter = re.search(rf"EXPENSE RATIO\s*\(As On ({_DATE})\)\s*(.*?)Regular\s*:\s*([\d.]+%)\s*Direct\s*:\s*([\d.]+%)",
                    flat, re.I)
    if ter:
        basis = re.sub(r"\^\s*$", "", ter.group(2).strip()).strip()
        add("Expense ratio",
            f"{pre}, the expense ratio (TER) of {scheme} as on {ter.group(1)} is {ter.group(3)} for the "
            f"Regular Plan and {ter.group(4)} for the Direct Plan"
            + (f" ({basis[0].lower() + basis[1:]})" if basis else "") + ".")

    risk_block = _between(flat, r"Changes in Risk-o-Meter of scheme", [r"Changes in Credit Quality",
                                                                       r"Important Weblinks"])
    if risk_block:
        months = re.findall(r"\(([A-Za-z]+ \d{4})\)", risk_block)
        direct = re.search(rf"Direct\s+({_RISK_LEVEL})\s+({_RISK_LEVEL})", risk_block, re.I)
        regular = re.search(rf"Regular\s+({_RISK_LEVEL})\s+({_RISK_LEVEL})", risk_block, re.I)
        if direct or regular:
            month = months[1] if len(months) > 1 else "the current month"
            bits = []
            if regular:
                bits.append(f"{_title_case_risk(regular.group(2))} for the Regular Plan")
            if direct:
                bits.append(f"{_title_case_risk(direct.group(2))} for the Direct Plan")
            add("Riskometer (risk level)",
                f"{pre}, the scheme riskometer (risk level) of {scheme} for {month} is " + " and ".join(bits) + ".")

    plans = _between(flat, r"PLANS & OPTIONS\s*:", [r"IDCW History", r"SEGMENT-WISE", r"Additional Disclosure"])
    if plans and plans.strip():
        add("Plans and options", f"{pre}, plans and options of {scheme}: {_sentence(plans)}")


def _extract_factsheet(reader: PdfReader, entry: dict) -> list[Section]:
    cache: dict[int, str] = {}
    pages = _factsheet_pages(reader, cache)
    targets = [sch for sch in SCHEME_NAMES if sch in pages]

    all_text = "\n".join(cache[i] for sch in targets for i in pages[sch])
    as_of = re.search(rf"Data is as of ({_DATE})", _flat(all_text))
    if not as_of and 0 in cache:
        as_of = re.search(rf"({_DATE})", cache[0])
    date = as_of.group(1) if as_of else None
    pre = "As per the HDFC Mutual Fund factsheet" + (f" (data as of {date})" if date else "")

    s: list[Section] = []
    covered = ", ".join(f"{sch} (pages {pages[sch][0] + 1}-{pages[sch][-1] + 1})" for sch in targets)
    _add(s, "About this factsheet",
         f"{entry.get('title', 'HDFC MF Factsheet')} is HDFC Mutual Fund's official monthly factsheet"
         + (f", with data as of {date}" if date else "")
         + ". It covers scheme details and performance for all HDFC Mutual Fund schemes. "
         + (f"Scheme facts (not performance) are taken from the pages for {covered}." if covered else ""))

    # ELSS tax benefit: contents page lists it under "TAX SAVINGS", described on the same page.
    tax_desc = None
    for i in sorted(cache)[:12]:
        t = _flat(cache[i])
        m = re.search(r"TAX SAVINGS\s+(This scheme is eligible to provide tax deduction under Section 80C[^.]*\.)", t)
        listed = re.search(r"TAX SAVINGS\s+HDFC ELSS", t)
        if m and listed:
            tax_desc = m.group(1)
            break

    for sch in targets:
        text = "\n".join(cache[i] for i in pages[sch])
        _factsheet_scheme_sections(text, sch, pre, s)
        if sch == "HDFC ELSS Tax Saver Fund" and tax_desc:
            _add(s, f"Tax treatment - {sch}",
                 f"{pre}, {sch} is listed under the \"Tax Savings\" goal-based solutions, described as: "
                 f"\"{tax_desc}\"", scheme=sch)
    return s


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def extract(raw: bytes, entry: dict) -> tuple[str, list[Section]]:
    """Extract (title, sections) from a corpus PDF (`config.CORPUS` entry)."""
    title = entry.get("title") or entry.get("scheme", "")
    try:
        reader = PdfReader(io.BytesIO(raw))
    except Exception as exc:  # noqa: BLE001 — unreadable PDF: no sections, no crash
        log.warning("cannot open PDF %s: %s", entry.get("doc_id"), exc)
        return title, []

    source_type = entry.get("source_type")
    try:
        if source_type == "pdf_factsheet":
            return title, _extract_factsheet(reader, entry)
        if source_type == "pdf_scheme_doc":
            first = _read_pages(reader, range(min(2, len(reader.pages))))
            head = " ".join(first.values()).upper()
            if "SCHEME SUMMARY DOCUMENT" in head:
                return title, _extract_summary(reader, entry)
            return title, _extract_kim(reader, entry)
    except Exception as exc:  # noqa: BLE001 — never let one malformed PDF break ingestion
        log.warning("PDF extraction failed for %s: %s", entry.get("doc_id"), exc)
        return title, []
    raise ValueError(f"pdf_extractor cannot handle source_type {source_type!r}")
