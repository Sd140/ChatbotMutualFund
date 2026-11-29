"""Phase 0: confirm the Groq API key works and the configured LLM model exists.

Run: python -m scripts.check_groq
"""
import sys

from groq import Groq

from src import config


def main() -> int:
    if not config.GROQ_API_KEY:
        print("GROQ_API_KEY is not set. Add it to .env (see .env.example).")
        return 1

    ids = sorted(m.id for m in Groq(api_key=config.GROQ_API_KEY).models.list().data)
    print("Models available to this key:")
    for model_id in ids:
        print(f"  {model_id}")

    available = config.LLM_MODEL in ids
    print(f"\nConfigured model: {config.LLM_MODEL}")
    print(f"Configured model available: {available}")
    if not available:
        qwen = [m for m in ids if "qwen" in m.lower()]
        print("Qwen models you could use instead:", ", ".join(qwen) or "none")
    return 0 if available else 2


if __name__ == "__main__":
    sys.exit(main())
