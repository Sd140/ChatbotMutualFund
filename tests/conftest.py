"""Shared fixtures and auto-skips for tests that need the index or the LLM."""
import pytest

from src import config


def _index_ready() -> bool:
    try:
        from src.phase3_embedding.embedder import get_collection
        return get_collection().count() > 0
    except Exception:
        return False


def pytest_runtest_setup(item):
    if item.get_closest_marker("index") or item.get_closest_marker("llm"):
        if not _index_ready():
            pytest.skip("ChromaDB index is empty: run `python scripts/ingest.py` first")
    if item.get_closest_marker("llm") and not config.GROQ_API_KEY:
        pytest.skip("GROQ_API_KEY not set")


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from src.api.main import app

    with TestClient(app) as c:  # runs the lifespan (model warm-up)
        yield c
