"""Phase 5 CLI: ask the assistant a question from the terminal.

Run: python -m scripts.ask "What is the exit load of HDFC Mid Cap Fund?"
"""
import logging
import sys

from src.phase5_generation.generator import answer


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="  [log] %(message)s")
    logging.getLogger("faq").setLevel(logging.INFO)  # only our own request log
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        print('Usage: python -m scripts.ask "your question"')
        return 1
    r = answer(question)
    print(f"Q: {question}")
    print(f"  type:    {r.type}")
    print(f"  answer:  {r.answer}")
    print(f"  source:  {r.source_url}")
    print(f"  {r.last_updated or '(no last-updated line)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
