"""Repository for persistent document metadata."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from src.storage.database import StorageDatabase
from src.storage.models import DocumentRecord, DocumentStatus


class DocumentRepository:
    """Persist and query document lifecycle metadata."""

    def __init__(self, database: StorageDatabase) -> None:
        self.database = database

    def initialize(self) -> None:
        """Ensure the metadata schema exists before use."""
        self.database.initialize()

    def create(self, document: DocumentRecord) -> None:
        """Insert one document record atomically."""
        self.initialize()
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO documents (
                    id, user_id, original_filename, stored_filename, relative_path, sha256,
                    mime_type, size_bytes, status, error_code, error_message,
                    index_chunk_count, indexed_at, created_at, updated_at, deleted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                _document_values(document),
            )

    def get(
        self,
        document_id: str,
        owner_id: str | None = None,
    ) -> DocumentRecord | None:
        """Return one document record by UUID when it exists."""
        self.initialize()
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ? AND user_id IS ?",
                (document_id, owner_id),
            ).fetchone()
        return _to_document(row) if row is not None else None

    def find_active_by_sha256(
        self,
        sha256: str,
        owner_id: str | None = None,
    ) -> DocumentRecord | None:
        """Return active duplicate content when present."""
        self.initialize()
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE sha256 = ? AND user_id IS ? "
                "AND status != 'deleted' "
                "ORDER BY created_at LIMIT 1",
                (sha256, owner_id),
            ).fetchone()
        return _to_document(row) if row is not None else None

    def active_document_count(self, owner_id: str | None = None) -> int:
        """Return document count excluding soft-deleted records."""
        return self._count("status != 'deleted' AND user_id IS ?", owner_id)

    def retained_document_bytes(self, owner_id: str | None = None) -> int:
        """Return bytes recorded for all retained original files."""
        return self._sum_sizes(owner_id)

    def list_for_owner(self, owner_id: str) -> list[DocumentRecord]:
        """Return non-deleted documents owned by one authenticated user."""
        self.initialize()
        with self.database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM documents WHERE user_id = ? AND status != 'deleted' "
                "ORDER BY created_at DESC",
                (owner_id,),
            ).fetchall()
        return [_to_document(row) for row in rows]

    def mark_indexing(self, document_id: str, owner_id: str) -> bool:
        """Mark an owned document as indexing before vector writes begin."""
        return self._update_index_state(
            document_id, owner_id, "indexing", None, None, None
        )

    def mark_indexed(self, document_id: str, owner_id: str, chunk_count: int) -> bool:
        """Persist a completed indexing state and evidence count."""
        return self._update_index_state(
            document_id,
            owner_id,
            "indexed",
            chunk_count,
            _utc_now(),
            None,
        )

    def mark_index_failed(self, document_id: str, owner_id: str) -> bool:
        """Persist a safe generic indexing failure without raw document detail."""
        return self._update_index_state(
            document_id,
            owner_id,
            "failed",
            None,
            None,
            "indexing_failed",
        )

    def soft_delete(self, document_id: str, owner_id: str | None = None) -> bool:
        """Mark metadata deleted while retaining the original file."""
        self.initialize()
        timestamp = _utc_now()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE documents
                SET status = 'deleted', deleted_at = ?, updated_at = ?
                WHERE id = ? AND user_id IS ? AND status != 'deleted'
                """,
                (timestamp, timestamp, document_id, owner_id),
            )
        return cursor.rowcount == 1

    def _update_index_state(
        self,
        document_id: str,
        owner_id: str,
        status: str,
        chunk_count: int | None,
        indexed_at: str | None,
        error_code: str | None,
    ) -> bool:
        self.initialize()
        timestamp = _utc_now()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE documents
                SET status = ?, index_chunk_count = COALESCE(?, index_chunk_count),
                    indexed_at = ?, error_code = ?, error_message = NULL, updated_at = ?
                WHERE id = ? AND user_id = ? AND status != 'deleted'
                """,
                (
                    status,
                    chunk_count,
                    indexed_at,
                    error_code,
                    timestamp,
                    document_id,
                    owner_id,
                ),
            )
        return cursor.rowcount == 1

    def _count(self, condition: str, owner_id: str | None) -> int:
        self.initialize()
        with self.database.transaction() as connection:
            row = connection.execute(
                f"SELECT COUNT(*) AS document_count FROM documents WHERE {condition}",
                (owner_id,),
            ).fetchone()
        return int(row["document_count"])

    def _sum_sizes(self, owner_id: str | None) -> int:
        self.initialize()
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) AS total_size "
                "FROM documents WHERE user_id IS ?",
                (owner_id,),
            ).fetchone()
        return int(row["total_size"])


def _document_values(document: DocumentRecord) -> Iterable[object]:
    return (
        document.id,
        document.owner_id,
        document.original_filename,
        document.stored_filename,
        document.relative_path,
        document.sha256,
        document.mime_type,
        document.size_bytes,
        document.status.value,
        document.error_code,
        document.error_message,
        document.index_chunk_count,
        _to_timestamp(document.indexed_at) if document.indexed_at else None,
        _to_timestamp(document.created_at),
        _to_timestamp(document.updated_at),
        _to_timestamp(document.deleted_at) if document.deleted_at else None,
    )


def _to_document(row) -> DocumentRecord:
    return DocumentRecord(
        id=str(row["id"]),
        owner_id=row["user_id"],
        original_filename=str(row["original_filename"]),
        stored_filename=str(row["stored_filename"]),
        relative_path=str(row["relative_path"]),
        sha256=str(row["sha256"]),
        mime_type=str(row["mime_type"]),
        size_bytes=int(row["size_bytes"]),
        status=DocumentStatus(str(row["status"])),
        error_code=row["error_code"],
        error_message=row["error_message"],
        index_chunk_count=int(row["index_chunk_count"]),
        indexed_at=_from_timestamp(str(row["indexed_at"])) if row["indexed_at"] else None,
        created_at=_from_timestamp(str(row["created_at"])),
        updated_at=_from_timestamp(str(row["updated_at"])),
        deleted_at=_from_timestamp(str(row["deleted_at"])) if row["deleted_at"] else None,
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _from_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value)
