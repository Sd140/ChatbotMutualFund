"""Data contracts shared between RAG phases (see data/architecture.md §4)."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


# amc/scheme: Groww pages; document: official AMC PDFs (KIM, scheme summary,
# factsheet); help: statement / how-to pages; education: AMFI / SEBI pages.
PageType = Literal["amc", "scheme", "document", "help", "education"]


class Section(BaseModel):
    heading: str
    text: str
    # Optional per-section scheme override, for documents that cover several
    # schemes (e.g. the AMC factsheet). Falls back to Document.scheme.
    scheme: Optional[str] = None


class Document(BaseModel):
    """Output of Phase 1 (Loading): one per corpus URL."""

    doc_id: str
    url: str
    scheme: str
    page_type: PageType
    title: str
    sections: list[Section] = Field(default_factory=list)
    fetched_at: str  # ISO date; drives "Last updated from sources"


class ChunkMetadata(BaseModel):
    url: str
    scheme: str
    page_type: PageType
    section: str
    fetched_at: str
    chunk_index: int
    chunk_type: Literal["fact", "prose"]


class Chunk(BaseModel):
    """Output of Phase 2 (Chunking)."""

    chunk_id: str
    text: str
    metadata: ChunkMetadata


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


ResponseType = Literal["answer", "refusal", "performance", "pii_blocked", "no_info", "clarify"]


class ChatResponse(BaseModel):
    type: ResponseType
    answer: str
    source_url: Optional[str] = None
    last_updated: Optional[str] = None
