"""Vercel entry point.

Vercel's FastAPI support looks for an ASGI `app` in a root-level `app.py`.
Static files in `public/` are served by Vercel's CDN; everything else
(/api/*, /health) is routed to this app.

Local run: uvicorn app:app --port 8000
"""
from src.api.main import app

__all__ = ["app"]
