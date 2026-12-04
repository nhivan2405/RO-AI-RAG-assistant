"""Domain models for document metadata persistence."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class DocumentStatus(StrEnum):
    """Document lifecycle states prepared for later indexing."""

    STORED = "stored"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"
    DELETED = "deleted"


@dataclass(frozen=True)
class DocumentRecord:
    """Persistent metadata for one original document."""

    id: str
    owner_id: str | None
    original_filename: str
    stored_filename: str
    relative_path: str
    sha256: str
    mime_type: str
    size_bytes: int
    status: DocumentStatus
    error_code: str | None
    error_message: str | None
    index_chunk_count: int
    indexed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
