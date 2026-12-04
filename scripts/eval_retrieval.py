"""Phase 4 evaluation: top-k hit rate, ambiguity handling, out-of-scope rejection.

Also prints the similarity distribution of in-scope vs out-of-scope questions
to help choose config.MIN_SIMILARITY.

Run: python -m scripts.eval_retrieval [--threshold 0.35]
"""
import argparse
import json
import sys
from pathlib import Path

from src import config
from src.phase4_retrieval.retriever import retrieve

EVAL_FILE = Path(__file__).resolve().parent.parent / "tests" / "eval_questions.json"
URL_BY_DOC = {d["doc_id"]: d["url"] for d in config.CORPUS}


def matches(item: dict, chunk) -> bool:
    """An eval item expects either a scheme + section, or one of several docs."""
    if "docs" in item:
        return chunk.metadata["url"] in {URL_BY_DOC[d] for d in item["docs"]}
    return (chunk.metadata["scheme"] == item["scheme"]
            and item["section_contains"] in chunk.metadata["section"].lower())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--threshold", type=float, default=config.MIN_SIMILARITY)
    args = parser.parse_args()
    items = json.loads(EVAL_FILE.read_text(encoding="utf-8"))

    in_scope = [i for i in items if "scheme" in i or "docs" in i]
    ambiguous = [i for i in items if i.get("expect_needs_scheme")]
    out_scope = [i for i in items if i.get("expect_empty")]

    print(f"Threshold: {args.threshold}   top_k: {config.TOP_K}\n")

    hits, leaks, in_best, misses = 0, 0, [], []
    print("In-scope questions")
    for item in in_scope:
        r = retrieve(item["q"], min_similarity=args.threshold)
        in_best.append(r.best_similarity)
        rank = next((n for n, c in enumerate(r.chunks, 1) if matches(item, c)), None)
        ok = rank is not None
        hits += ok
        print(f"  {'✔' if ok else '✘'} rank={rank or '-'} best={r.best_similarity:.3f}  {item['q']}")
        if not ok:
            misses.append((item, r))
        # Single-scheme questions must only return that scheme or the AMC page.
        if len(r.schemes) == 1:
            leaked = [c for c in r.chunks if c.metadata["scheme"] not in (r.schemes[0], "HDFC Mutual Fund", "General")]
            if leaked:
                leaks += 1
                print(f"      ✘ leaked other schemes: {[c.metadata['scheme'] for c in leaked]}")

    print("\nAmbiguous questions (should ask which scheme)")
    amb_ok = 0
    for item in ambiguous:
        r = retrieve(item["q"], min_similarity=args.threshold)
        amb_ok += r.needs_scheme
        print(f"  {'✔' if r.needs_scheme else '✘'} {item['q']}")

    print("\nOut-of-scope questions (should return nothing)")
    out_ok, out_best = 0, []
    for item in out_scope:
        r = retrieve(item["q"], min_similarity=args.threshold)
        out_best.append(r.best_similarity)
        empty = not r.chunks and not r.needs_scheme
        out_ok += empty
        print(f"  {'✔' if empty else '✘'} best={r.best_similarity:.3f}  {item['q']}")

    if misses:
        print("\nMisses (top results)")
        for item, r in misses:
            print(f"  Q: {item['q']}  (schemes detected: {r.schemes})")
            for c in r.chunks[:3]:
                print(f"     [{c.similarity:.3f}] {c.metadata['scheme']} | {c.metadata['section']}")

    hit_rate = hits / len(in_scope)
    print("\nSimilarity of best chunk")
    print(f"  in-scope:     min {min(in_best):.3f}  max {max(in_best):.3f}")
    print(f"  out-of-scope: min {min(out_best):.3f}  max {max(out_best):.3f}")
    print(f"  → any threshold in ({max(out_best):.3f}, {min(in_best):.3f}] separates them"
          if max(out_best) < min(in_best) else "  → ranges overlap; threshold is a trade-off")

    print("\nSummary")
    print(f"  Top-{config.TOP_K} hit rate:      {hits}/{len(in_scope)} = {hit_rate:.0%}")
    print(f"  Ambiguity detected:   {amb_ok}/{len(ambiguous)}")
    print(f"  Out-of-scope empty:   {out_ok}/{len(out_scope)}")
    print(f"  Cross-scheme leaks:   {leaks}")
    passed = (hit_rate >= 0.9 and amb_ok == len(ambiguous)
              and out_ok == len(out_scope) and leaks == 0)
    print("RESULT:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
