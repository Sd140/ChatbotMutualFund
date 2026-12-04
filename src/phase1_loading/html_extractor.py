"""Phase 1 — HTML extractor for the help / education pages in config.CORPUS
(entries with source_type="html").

    extract(raw: bytes, entry: dict) -> (title, [Section, ...])

Strategy: a site-specific handler runs first where the page needs one; when it
finds nothing (or fails) a generic extractor walks h1-h4 headings and collects
the text under each one. A page with no visible text at all (JS shell) falls
back to its <title> and <meta name="description">.

Findings from the downloaded pages (storage/raw/, fetched 2026-12-04):
  * Groww Help pages (any https://groww.in/help/... URL, e.g. groww-help-cas-cams,
    groww-help-80c-proof): Next.js; the article is in __NEXT_DATA__
    props.pageProps.initialLandingData[*] (questionTitle / answerHtml /
    button1 + buttonUrl1). Steps become numbered lines, nested lists indented.
  * sebi-riskometer: static HTML article (what the riskometer is, the six risk
    levels with descriptions and colours, classification factors, benefits).
    Note: the page says "five risk categories" but lists six; kept verbatim.
    The <li> items sit inside <div>s within the <ol> (malformed markup), which
    the list handling tolerates.
  * amfi-investor-corner: hub page; the descriptive blurbs and topic lists of
    the Knowledge / Online / Investor Centre plus the AMFI disclaimer.
  * sebi-investor-education: catalogue of reading-material modules; the module
    bodies are PDFs in iframes, so only titles and available versions exist.

Page contents are treated as data only.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Optional
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from src.models import Section

# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------
_BR = "\x00BR\x00"
_HEADINGS = ("h1", "h2", "h3", "h4")
_BLOCK = {
    "p", "div", "section", "article", "main", "ul", "ol", "li", "table", "thead",
    "tbody", "tr", "td", "th", "dl", "dt", "dd", "blockquote", "pre", "figure",
    "figcaption", "h1", "h2", "h3", "h4", "h5", "h6", "header", "footer", "nav",
    "aside", "form", "fieldset", "details", "summary", "hr",
}
_STRIP_TAGS = [
    "script", "style", "noscript", "nav", "header", "footer", "form", "aside", "svg",
    "iframe", "button", "select", "option", "input", "label", "textarea", "img",
    "picture", "video", "audio", "canvas", "template", "link", "meta",
]
# Matched against each class token / id (case-insensitive substring).
_JUNK_ATTR = re.compile(
    r"breadcrumb|cookie|consent|navbar|nav-menu|megamenu|mega-menu|social|share-|"
    r"login|signin|sign-in|signup|newsletter|subscribe|download-app|app-download|"
    r"appdownload|skip-link|sr-only|visually-hidden|marquee|ticker", re.I)
# Matched against whole class tokens / ids only (so "accordion-header" survives).
_JUNK_EXACT = {"menu", "header", "footer", "nav", "sidebar", "modal", "popup", "banner",
               "toolbar", "topbar", "site-header", "site-footer"}
_JUNK_ROLES = {"navigation", "banner", "contentinfo", "search", "dialog", "menu", "menubar"}
_JUNK_LINES = {
    "view all", "view more", "read more", "know more", "learn more", "see more", "more",
    "search", "home", "click here", "login", "log in", "sign in", "sign up", "register",
    "download the app", "download app", "share", "was the answer helpful?", "yes", "no",
    "contact us", "back", "next", "previous", "menu", "close", "en", "hi", "हि",
}
_UI_LINE = re.compile(r"\b(button below|click the button|press the .{0,20}button)\b", re.I)


def _norm(text: str) -> str:
    """Collapse whitespace; keep <br> line breaks; tidy space before punctuation."""
    text = text.replace("​", "").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    text = text.replace(_BR, "\n")
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = re.sub(r"\n{2,}", "\n", text)
    text = re.sub(r" +([,.:;!?])", r"\1", text)
    return text.strip()


def _inline(node) -> str:
    if isinstance(node, NavigableString):
        return _norm(str(node))
    return _norm(node.get_text(""))


def _has_block(tag: Tag) -> bool:
    return tag.find(lambda t: isinstance(t, Tag) and t.name in _BLOCK) is not None


def _is_junk_tag(tag: Tag) -> bool:
    if tag.attrs is None:
        return False
    if (tag.get("role") or "").lower() in _JUNK_ROLES:
        return True
    if (tag.get("aria-hidden") or "").lower() == "true":
        return True
    tokens = list(tag.get("class") or [])
    if tag.get("id"):
        tokens.append(tag["id"])
    for tok in tokens:
        if tok.lower() in _JUNK_EXACT or _JUNK_ATTR.search(tok):
            return True
    return False


def _strip_boilerplate(soup: BeautifulSoup) -> None:
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    for br in soup.find_all("br"):
        br.replace_with(_BR)
    for tag in soup.find_all(_STRIP_TAGS):
        if not tag.decomposed:
            tag.decompose()
    for tag in soup.find_all(True):
        if not tag.decomposed and _is_junk_tag(tag):
            tag.decompose()


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


# ---------------------------------------------------------------------------
# Linearise HTML into events: ("h", level, text) / ("p", text) / ("li", text)
# ---------------------------------------------------------------------------
def _events(node: Tag, out: list) -> None:
    run: list[str] = []

    def flush() -> None:
        text = _norm("".join(run))
        run.clear()
        for line in text.split("\n"):
            if line:
                out.append(("p", line))

    for child in node.children:
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            run.append(str(child))
            continue
        if not isinstance(child, Tag):
            continue
        name = child.name
        if name not in _BLOCK and not _has_block(child):
            run.append(child.get_text(""))
            continue
        flush()
        if name in _HEADINGS:
            text = _inline(child).replace("\n", " ")
            if text:
                out.append(("h", int(name[1]), text))
        elif name in ("ul", "ol"):
            _list_events(child, out, 0)
        elif name == "li":  # stray <li> outside a list
            text = _inline(child).replace("\n", " ")
            if text:
                out.append(("li", f"- {text}"))
        elif name == "table":
            for tr in child.find_all("tr"):
                cells = [_inline(c).replace("\n", " ") for c in tr.find_all(["th", "td"])]
                cells = [c for c in cells if c]
                if cells:
                    out.append(("p", " | ".join(cells)))
        elif name == "hr":
            continue
        else:
            _events(child, out)
    flush()


def _list_events(lst: Tag, out: list, depth: int) -> None:
    """Emit one line per item of `lst`. Tolerates <li> wrapped in <div>s inside
    the list; nested lists are emitted after their item, indented."""
    n = 0
    for li in lst.find_all("li"):
        if li.find_parent(["ul", "ol"]) is not lst:
            continue  # belongs to a nested list
        n += 1
        marker = f"{n}." if lst.name == "ol" else "-"
        if li.find(_HEADINGS):
            _events(li, out)
            continue
        own = "".join(str(t) for t in li.find_all(string=True)
                      if not isinstance(t, Comment) and t.find_parent(["ul", "ol"]) is lst)
        text = _norm(own).replace("\n", " ")
        if text:
            out.append(("li", "  " * depth + f"{marker} {text}"))
        for sub in li.find_all(["ul", "ol"]):
            if sub.find_parent("li") is li:
                _list_events(sub, out, depth + 1)


def _fragment_lines(html_fragment: str) -> list[str]:
    soup = _soup(f"<div id='__frag'>{html_fragment or ''}</div>")
    for a in soup.find_all("a", href=True):  # keep link targets as text
        href = a["href"].strip()
        if href.startswith(("http://", "https://")) and href not in a.get_text():
            a.append(f" ({href})")
    _strip_boilerplate(soup)
    root = soup.find(id="__frag") or soup
    events: list = []
    _events(root, events)
    return [e[-1] for e in events]


# ---------------------------------------------------------------------------
# Generic extractor
# ---------------------------------------------------------------------------
def _keep_line(line: str, heading_texts: set[str]) -> bool:
    key = line.lower().lstrip("-0123456789. ").strip()
    if not re.search(r"[A-Za-z]", line):
        return False
    if key in _JUNK_LINES or _UI_LINE.search(line):
        return False
    if key in heading_texts:  # tab labels repeating a heading
        return False
    return True


def _is_link_dump(lines: list[str]) -> bool:
    """Only bare list items / labels without any explanatory text."""
    if not lines:
        return True
    prose = [ln for ln in lines if not re.match(r"^\s*(-|\d+\.)\s", ln)]
    described = [ln for ln in lines if ":" in ln]
    long_prose = [ln for ln in prose if len(ln) >= 40]
    return not long_prose and not described


def _generic_sections(html: str, source: str,
                      rename: Optional[dict[str, str]] = None) -> list[Section]:
    soup = _soup(html)
    _strip_boilerplate(soup)
    root = soup.find("main") or soup.body or soup
    events: list = []
    _events(root, events)

    heading_texts = {e[2].lower() for e in events if e[0] == "h"}
    raw: list[dict] = []
    cur = {"level": 0, "heading": None, "lines": []}
    seen_long: set[str] = set()
    for ev in events:
        if ev[0] == "h":
            raw.append(cur)
            cur = {"level": ev[1], "heading": ev[2], "lines": []}
            continue
        line = ev[1]
        if not _keep_line(line, heading_texts - {(cur["heading"] or "").lower()}):
            continue
        if re.match(r"^disclaimer\b", line, re.I):
            raw.append(cur)
            cur = {"level": 1, "heading": "Disclaimer", "lines": []}
        key = line.lower()
        if len(key) > 40 and key in seen_long:
            continue
        seen_long.add(key)
        if line not in cur["lines"]:
            cur["lines"].append(line)
    raw.append(cur)

    has_headings = any(r["heading"] for r in raw)
    if has_headings:  # drop pre-heading banners / breadcrumbs
        raw = [r for r in raw if r["heading"]]

    # Fold short leaf sub-sections (cards, tab labels) into their parent as bullets.
    kept: list[dict] = []
    stack: list[dict] = []
    for i, sec in enumerate(raw):
        while stack and stack[-1]["level"] >= sec["level"]:
            stack.pop()
        parent = stack[-1] if stack else None
        body = " ".join(sec["lines"])
        is_leaf = i + 1 >= len(raw) or raw[i + 1]["level"] <= sec["level"]
        if parent is not None and sec["heading"] and is_leaf and len(body) <= 200:
            parent["lines"].append(f"- {sec['heading']}: {body}" if body
                                   else f"- {sec['heading']}")
            continue
        kept.append(sec)
        stack.append(sec)

    rename = rename or {}
    sections: list[Section] = []
    for sec in kept:
        if _is_link_dump(sec["lines"]):
            continue
        heading = sec["heading"] or source
        heading = rename.get(heading.lower(), f"{source}: {heading}"
                             if source.lower() not in heading.lower() else heading)
        sections.append(Section(heading=heading, text="\n".join(sec["lines"])))
    return sections


def _meta_fallback(html: str, heading: str) -> list[Section]:
    """Last resort for JS shells: <title> + meta description (real page text)."""
    soup = _soup(html)
    lines = []
    if soup.title and soup.title.string:
        title = _norm(soup.title.string).strip(": ")
        if title:
            lines.append(title.rstrip(".") + ".")
    for attrs in ({"name": "description"}, {"property": "og:description"}):
        meta = soup.find("meta", attrs=attrs)
        if meta and meta.get("content"):
            desc = _norm(meta["content"])
            if desc and desc not in lines:
                lines.append(desc)
            break
    if not lines:
        return []
    return [Section(heading=heading, text="\n".join(lines))]


# ---------------------------------------------------------------------------
# Site handlers
# ---------------------------------------------------------------------------
def _find_dicts(obj, pred: Callable[[dict], bool]):
    if isinstance(obj, dict):
        if pred(obj):
            yield obj
        for v in obj.values():
            yield from _find_dicts(v, pred)
    elif isinstance(obj, list):
        for v in obj:
            yield from _find_dicts(v, pred)


# Descriptive headings for known Groww Help articles (keyed by questionId);
# other articles get a heading derived from the question title.
_GROWW_HELP_HEADINGS = {
    "how-to-generate-my-consolidated-account-statement--cas--from-the-cams-website--60":
        "How to get the Consolidated Account Statement (CAS) from CAMS (Groww Help)",
    "where-can-i-get-the-tax-proof-for-section-80c":
        "How to download the ELSS statement as Section 80C tax proof on Groww",
}


def _groww_heading(question: str, question_id: str) -> str:
    if question_id in _GROWW_HELP_HEADINGS:
        return _GROWW_HELP_HEADINGS[question_id]
    h = question.strip().rstrip("?").strip() or "Groww Help article"
    h = re.sub(r"^how (do|can|should) i\b", "How to", h, flags=re.I)
    h = re.sub(r"^where (do|can|should) i\b", "Where to", h, flags=re.I)
    return f"{h} (Groww Help)"


def _groww_help(html: str, entry: dict) -> list[Section]:
    """Any Groww Help Centre article: question + full answer from __NEXT_DATA__."""
    tag = _soup(html).find("script", id="__NEXT_DATA__")
    if tag is None or not tag.string:
        return []
    data = json.loads(tag.string)
    slug = urlsplit(entry.get("url", "")).path.rstrip("/").rsplit("/", 1)[-1]
    items = list(_find_dicts(data, lambda d: "questionTitle" in d and "answerHtml" in d))
    if not items:
        return []
    item = next((d for d in items if d.get("questionId") == slug), items[0])

    question = _norm(item.get("questionTitle") or "")
    answer = [ln for ln in _fragment_lines(item.get("answerHtml") or "")
              if _keep_line(ln, set())]
    if not answer and item.get("answerText"):
        answer = [ln for ln in _norm(item["answerText"]).split("\n")
                  if ln and _keep_line(ln, set())]
    if not answer:
        return []
    lines = [f"Question: {question}"] if question else []
    lines += answer
    button, url = item.get("button1"), item.get("buttonUrl1")
    if button and url and url.startswith("https://"):
        lines.append(f"Link behind the page's '{button}' button: {url}")
    heading = _groww_heading(question, item.get("questionId") or slug)
    return [Section(heading=heading, text="\n".join(lines))]


def _split_sections(sections: list[Section],
                    splits: list[tuple[str, str]]) -> list[Section]:
    """Start a new section (with the given heading) at lines beginning with a
    marker prefix (case-insensitive); unmatched sections pass through."""
    out: list[Section] = []
    for sec in sections:
        heading, buf = sec.heading, []
        for line in sec.text.split("\n"):
            key = line.strip().lower()
            new = next((h for prefix, h in splits if key.startswith(prefix)), None)
            if new and buf:
                out.append(Section(heading=heading, text="\n".join(buf)))
                heading, buf = new, []
            elif new:
                heading = new
            buf.append(line)
        if buf:
            out.append(Section(heading=heading, text="\n".join(buf)))
    return out


_SEBI_RISK_RENAME = {
    "understanding the riskometer": "Understanding the riskometer (SEBI)",
    "what is a riskometer?": "What is the riskometer (SEBI)",
    "how does the riskometer work?": "Riskometer risk levels (SEBI)",
    "benefits of the riskometer": "Benefits of the riskometer (SEBI)",
}
_SEBI_RISK_SPLITS = [
    ("each level is color-coded", "Riskometer risk level colours (SEBI)"),
    ("the classification is based on", "What the riskometer classification is based on (SEBI)"),
    ("- the risk levels are reviewed", "Riskometer rules for fund houses (SEBI)"),
]


def _sebi_riskometer(html: str, entry: dict) -> list[Section]:
    sections = _generic_sections(html, "SEBI riskometer", _SEBI_RISK_RENAME)
    return _split_sections(sections, _SEBI_RISK_SPLITS)


_AMFI_IC_RENAME = {
    "investor corner": "AMFI Investor Corner overview",
    "knowledge centre": "AMFI Knowledge Centre: mutual fund basics topics",
    "online centre": "AMFI Online Centre: investor services",
    "investor centre": "AMFI Investor Centre: how-to topics for investors",
    "investor awareness program": "AMFI Investor Awareness Programmes",
    "disclaimer": "AMFI disclaimer on mutual fund information",
}


def _amfi_investor_corner(html: str, entry: dict) -> list[Section]:
    return _generic_sections(html, "AMFI Investor Corner", _AMFI_IC_RENAME)


_MF_RELEVANT = re.compile(r"mutual fund|exchange traded fund|\betfs?\b", re.I)


def _sebi_reading_material(html: str, entry: dict) -> list[Section]:
    soup = _soup(html)
    modules: list[tuple[str, str, list[str]]] = []  # (group, title, versions)
    for btn in soup.select(".nav-link[data-bs-target], .nav-link[aria-controls]"):
        if btn.find_parent(class_="tab-pane"):
            continue  # language / version buttons inside a module pane
        label = _inline(btn).replace("\n", " ")
        if not label:
            continue
        item = btn.find_parent(class_="accordion-item")
        hdr = item.find(class_="accordion-header") if item else None
        group = _inline(hdr) if hdr else ""
        target = (btn.get("data-bs-target") or "").lstrip("#") or btn.get("aria-controls")
        pane = soup.find(id=target) if target else None
        versions: list[str] = []
        title = label
        if pane is not None:
            h3 = pane.find(["h3", "h4"])
            if h3:
                title = _inline(h3).replace("\n", " ") or label
            for b in pane.select(".nav-link"):
                v = _inline(b)
                if v and v not in versions:
                    versions.append(v)
        modules.append((group, title if group != "Presentations" else label, versions))
    if not modules:
        return []

    def fmt(title: str, versions: list[str]) -> str:
        return f"- {title}" + (f" (available as: {', '.join(versions)})" if versions else "")

    h1 = soup.find("h1")
    page = _inline(h1) if h1 else "Investor Education Reading Material"
    sections: list[Section] = []

    mf = [fmt(t, v) for g, t, v in modules if _MF_RELEVANT.search(t)]
    if mf:
        sections.append(Section(
            heading="SEBI investor education: mutual fund reading material",
            text="\n".join([f"Mutual fund modules listed on SEBI's {page} page:"] + mf)))

    reading = [fmt(t, v) for g, t, v in modules if not g]
    if reading:
        sections.append(Section(
            heading="SEBI investor education: reading material modules",
            text="\n".join([f"Reading material listed on SEBI's {page} page:"] + reading)))

    groups: dict[str, list[str]] = {}
    for g, t, v in modules:
        if g:
            groups.setdefault(g, []).append(t if g != "Presentations" else fmt(t, v))
    if "Presentations" in groups:
        sections.append(Section(
            heading="SEBI investor education: presentations",
            text="\n".join([f"Presentations listed on SEBI's {page} page:"]
                           + groups.pop("Presentations"))))
    for g, titles in groups.items():  # e.g. MCQs on Commodity Derivatives
        short = [re.sub(rf"^{re.escape(g)}\s*-\s*(CDMRD\s+)?", "", t) for t in titles]
        sections.append(Section(heading=f"SEBI investor education: {g}",
                                text=f"{g} on SEBI's {page} page: {', '.join(short)}."))
    return sections


_HANDLERS: dict[str, Callable[[str, dict], list[Section]]] = {
    "sebi-riskometer": _sebi_riskometer,
    "amfi-investor-corner": _amfi_investor_corner,
    "sebi-investor-education": _sebi_reading_material,
}


def _handler_for(entry: dict) -> Optional[Callable[[str, dict], list[Section]]]:
    parts = urlsplit(entry.get("url", ""))
    host = parts.netloc.lower()
    if (host == "groww.in" or host.endswith(".groww.in")) and parts.path.startswith("/help/"):
        return _groww_help
    return _HANDLERS.get(entry.get("doc_id", ""))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def extract(raw: bytes, entry: dict) -> tuple[str, list[Section]]:
    html = raw.decode("utf-8", errors="replace")
    title = entry.get("title") or entry.get("doc_id", "")
    source = title or "Page"

    sections: list[Section] = []
    handler = _handler_for(entry)
    if handler is not None:
        try:
            sections = handler(html, entry)
        except Exception:  # never fail ingestion on a layout change
            sections = []
    if not sections:
        try:
            sections = _generic_sections(html, source)
        except Exception:
            sections = []
    if not sections:
        sections = _meta_fallback(html, source)
    if not sections:
        text = _norm(_soup(html).get_text(" "))[:500]
        sections = [Section(heading=source, text=text or title)]
    return title, sections
