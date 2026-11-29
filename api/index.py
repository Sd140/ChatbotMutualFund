"""Vercel serverless function entry point.

Every Python file in the top-level `api/` folder becomes a Vercel function,
regardless of the project's framework preset. vercel.json rewrites /api/* and
/health here; Vercel passes the original path through, so FastAPI's routes
(/api/chat, /api/meta, /health) match unchanged. The UI in public/ is served
by Vercel's CDN.
"""
import sys
from pathlib import Path

# Make the project root importable (for `src.*`) inside the function bundle.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.api.main import app  # noqa: E402

__all__ = ["app"]
