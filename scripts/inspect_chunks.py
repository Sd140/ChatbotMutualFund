"""Phase 2 exit check: summarise chunks.jsonl.

Run: python -m scripts.inspect_chunks [--scheme "HDFC Mid Cap Fund"] [--all]
"""
import argparse
import statistics
import sys
from collections import Counter

from src import config
from src.models import Chunk

REQUIRED_FACT_SECTIONS = ["Expense ratio", "Exit load", "Minimum investment", "Benchmark", "Riskometer"]


def load_chunks() -> list[Chunk]:
    with config.CHUNKS_FILE.open(encoding="utf-8") as f:
        return [Chunk.model_validate_json(line) for line in f if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scheme", default="HDFC Mid Cap Fund", help="scheme whose fact chunks to print")
    parser.add_argument("--all", action="store_true", help="print every chunk")
    args = parser.parse_args()

    chunks = load_chunks()
    lengths = [len(c.text) for c in chunks]
    print(f"Total chunks: {len(chunks)}")
    print(f"Length: max {max(lengths)}, mean {statistics.mean(lengths):.0f}, min {min(lengths)} chars")

    print("\nBy scheme:")
    for scheme, n in Counter(c.metadata.scheme for c in chunks).items():
        print(f"  {scheme:<26} {n}")
    print("\nBy type:")
    for kind, n in Counter(c.metadata.chunk_type for c in chunks).items():
        print(f"  {kind:<6} {n}")

    shown = chunks if args.all else [c for c in chunks if c.metadata.scheme == args.scheme
                                     and c.metadata.chunk_type == "fact"]
    print(f"\n{'All chunks' if args.all else f'Fact chunks for {args.scheme}'}:")
    for c in shown:
        print(f"\n--- {c.chunk_id} ({len(c.text)} chars)\n{c.text}")

    print("\nChecks")
    ok = True
    max_ok = max(lengths) <= 1000
    ok &= max_ok
    print(f"  All chunks ≤ 1000 chars: {'✔' if max_ok else '✘'}")

    ids_ok = len({c.chunk_id for c in chunks}) == len(chunks)
    ok &= ids_ok
    print(f"  Unique chunk ids:        {'✔' if ids_ok else '✘'}")

    for scheme in config.FACTSHEET_URLS:
        required = REQUIRED_FACT_SECTIONS + (["Lock-in"] if "ELSS" in scheme else [])
        sections = [c.metadata.section for c in chunks
                    if c.metadata.scheme == scheme and c.metadata.chunk_type == "fact"]
        missing = [r for r in required if not any(s.startswith(r) for s in sections)]
        ok &= not missing
        print(f"  {scheme:<26} fact chunks {'✔' if not missing else '✘ missing ' + ', '.join(missing)}")

    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
