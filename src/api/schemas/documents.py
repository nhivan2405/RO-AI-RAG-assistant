"""Request and response schemas for authenticated document management."""
from datetime import datetime

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    """Public document metadata without local storage paths."""

    id: str
    filename: str
    mime_type: str
    size_bytes: int
    status: str
    index_chunk_count: int
    indexed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentOperationResponse(BaseModel):
    """Document response that declares whether work was reused."""

    document: DocumentResponse
    reused: bool


class DocumentListResponse(BaseModel):
    """Owned non-deleted documents available to the current user."""

    documents: list[DocumentResponse]
