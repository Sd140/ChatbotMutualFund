"""Phase 1 exit check: summarise documents.jsonl and verify key facts per scheme.

Run: python -m scripts.inspect_documents [--full]
"""
import argparse
import sys

from src import config
from src.models import Document

# fact name -> (section heading must contain, extra text the section must contain)
FACTS = {
    "expense_ratio": ("expense ratio", "%"),
    "exit_load": ("exit load", ""),
    "min_sip": ("minimum investment", "minimum sip"),
    "benchmark": ("benchmark", "index"),
    "riskometer": ("riskometer", "risk"),
}
ELSS_FACTS = {"lock_in": ("lock-in", "3 years")}


def load_documents() -> list[Document]:
    with config.DOCUMENTS_FILE.open(encoding="utf-8") as f:
        return [Document.model_validate_json(line) for line in f if line.strip()]


def has_fact(doc: Document, heading_kw: str, text_kw: str) -> bool:
    return any(heading_kw in s.heading.lower() and text_kw in s.text.lower() for s in doc.sections)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true", help="print every section's text")
    args = parser.parse_args()

    docs = load_documents()
    print(f"{len(docs)} documents in {config.DOCUMENTS_FILE.relative_to(config.ROOT)}\n")

    for doc in docs:
        print(f"## {doc.title}  [{doc.page_type}]  fetched {doc.fetched_at}")
        print(f"   {doc.url}")
        for s in doc.sections:
            print(f"   - {s.heading} ({len(s.text)} chars)")
            if args.full:
                for line in s.text.splitlines():
                    print(f"       {line}")
        print()

    print("Fact checklist")
    all_ok = True
    for doc in (d for d in docs if d.page_type == "scheme"):
        facts = dict(FACTS)
        if "elss" in doc.doc_id:
            facts.update(ELSS_FACTS)
        marks = []
        for fact, (heading_kw, text_kw) in facts.items():
            ok = has_fact(doc, heading_kw, text_kw)
            all_ok &= ok
            marks.append(f"{fact} {'✔' if ok else '✘'}")
        print(f"  {doc.scheme:<26} " + "  ".join(marks))

    urls_ok = {d.url for d in docs} == config.CORPUS_URLS and len(docs) == len(config.CORPUS)
    print(f"\nExactly the {len(config.CORPUS)} corpus URLs: {'✔' if urls_ok else '✘'}")
    print("RESULT:", "PASS" if all_ok and urls_ok else "FAIL")
    return 0 if all_ok and urls_ok else 1


if __name__ == "__main__":
    sys.exit(main())
