"""Coordinate document validation, original-file writes, and metadata persistence."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
import hashlib
import mimetypes
from pathlib import Path
from typing import Any, Mapping
from uuid import uuid4

from src.config import load_config
from src.storage.config import StorageSettings
from src.storage.database import StorageDatabase
from src.storage.exceptions import (
    DocumentValidationError,
    DuplicateContentError,
    StorageLimitError,
)
from src.storage.file_storage import OriginalFileStorage
from src.storage.models import DocumentRecord, DocumentStatus
from src.storage.repository import DocumentRepository


class DocumentStorageService:
    """Persist original documents and their metadata without RAG indexing."""

    def __init__(
        self,
        settings: StorageSettings,
        repository: DocumentRepository,
        file_storage: OriginalFileStorage,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.file_storage = file_storage

    def initialize(self) -> None:
        """Initialize SQLite metadata storage idempotently."""
        self.repository.initialize()

    def store_document(
        self,
        original_filename: str,
        content: bytes,
        mime_type: str | None = None,
        owner_id: str | None = None,
    ) -> DocumentRecord:
        """Persist one validated document or clean up the file when metadata fails."""
        suffix = self._validate_document(original_filename, content)
        content_hash = hashlib.sha256(content).hexdigest()
        self.initialize()
        self._reject_duplicate_content(content_hash, owner_id)
        self._enforce_storage_limits(len(content), owner_id)
        stored_filename = self.file_storage.new_filename(suffix)
        self.file_storage.write_bytes(stored_filename, content)
        document = self._build_record(
            original_filename,
            stored_filename,
            content_hash,
            len(content),
            mime_type,
            owner_id,
        )
        try:
            self.repository.create(document)
        except Exception:
            self.file_storage.remove(stored_filename)
            raise
        return document

    def store_or_reuse_document(
        self,
        original_filename: str,
        content: bytes,
        mime_type: str | None = None,
        owner_id: str | None = None,
    ) -> tuple[DocumentRecord, bool]:
        """Store new content or return the caller's active duplicate safely."""
        content_hash = hashlib.sha256(content).hexdigest()
        self.initialize()
        existing_document = self.repository.find_active_by_sha256(content_hash, owner_id)
        if existing_document is not None:
            return existing_document, True
        return self.store_document(original_filename, content, mime_type, owner_id), False

    def store_or_reuse_stream_document(
        self,
        original_filename: str,
        chunks: Iterable[bytes],
        mime_type: str | None = None,
        owner_id: str | None = None,
    ) -> tuple[DocumentRecord, bool]:
        """Stream an upload to disk without retaining the entire file in memory."""
        suffix = self._validate_document_name(original_filename)
        self.initialize()
        stored_filename = self.file_storage.new_filename(suffix)
        try:
            _, size_bytes, content_hash = self.file_storage.write_chunks(
                stored_filename, chunks, self.settings.max_file_size_bytes
            )
        except DocumentValidationError as error:
            raise StorageLimitError(
                "Document exceeds the configured file size limit"
            ) from error
        existing_document = self.repository.find_active_by_sha256(content_hash, owner_id)
        if existing_document is not None:
            self.file_storage.remove(stored_filename)
            return existing_document, True
        try:
            self._enforce_storage_limits(size_bytes, owner_id)
        except StorageLimitError:
            self.file_storage.remove(stored_filename)
            raise
        document = self._build_record(
            original_filename,
            stored_filename,
            content_hash,
            size_bytes,
            mime_type,
            owner_id,
        )
        try:
            self.repository.create(document)
        except Exception:
            self.file_storage.remove(stored_filename)
            raise
        return document, False

    def get_document(
        self,
        document_id: str,
        owner_id: str | None = None,
    ) -> DocumentRecord | None:
        """Return persisted metadata without reading document content."""
        return self.repository.get(document_id, owner_id)

    def soft_delete_document(
        self,
        document_id: str,
        owner_id: str | None = None,
    ) -> bool:
        """Soft-delete metadata while retaining the original file for later policy."""
        return self.repository.soft_delete(document_id, owner_id)

    def _validate_document(self, original_filename: str, content: bytes) -> str:
        if not isinstance(content, bytes):
            raise DocumentValidationError("Document content must be bytes")
        suffix = self._validate_document_name(original_filename)
        if len(content) > self.settings.max_file_size_bytes:
            raise StorageLimitError("Document exceeds the configured file size limit")
        return suffix

    def _reject_duplicate_content(
        self,
        content_hash: str,
        owner_id: str | None,
    ) -> None:
        existing_document = self.repository.find_active_by_sha256(content_hash, owner_id)
        if existing_document is not None:
            raise DuplicateContentError(existing_document.id)

    def _enforce_storage_limits(self, incoming_size: int, owner_id: str | None) -> None:
        self._enforce_active_document_limit(owner_id)
        current_size = self.repository.retained_document_bytes(owner_id)
        if current_size + incoming_size > self.settings.max_storage_bytes:
            raise StorageLimitError("Physical storage limit would be exceeded")

    def _validate_document_name(self, original_filename: str) -> str:
        suffix = _validate_original_filename(original_filename)
        if suffix not in self.settings.allowed_extensions:
            raise DocumentValidationError("Document extension is not supported")
        return suffix

    def _enforce_active_document_limit(self, owner_id: str | None) -> None:
        if (
            self.repository.active_document_count(owner_id)
            >= self.settings.max_active_documents
        ):
            raise StorageLimitError("Active document limit has been reached")

    def _build_record(
        self,
        original_filename: str,
        stored_filename: str,
        content_hash: str,
        size_bytes: int,
        mime_type: str | None,
        owner_id: str | None,
    ) -> DocumentRecord:
        timestamp = datetime.now(timezone.utc)
        return DocumentRecord(
            id=str(uuid4()),
            owner_id=owner_id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            relative_path=(Path(self.settings.originals_directory) / stored_filename).as_posix(),
            sha256=content_hash,
            mime_type=mime_type or _guess_mime_type(original_filename),
            size_bytes=size_bytes,
            status=DocumentStatus.STORED,
            error_code=None,
            error_message=None,
            index_chunk_count=0,
            indexed_at=None,
            created_at=timestamp,
            updated_at=timestamp,
            deleted_at=None,
        )


def create_document_storage(
    config: Mapping[str, Mapping[str, Any]] | None = None,
) -> DocumentStorageService:
    """Build document storage from configuration without RAG initialization."""
    resolved_config = config if config is not None else load_config()
    settings = StorageSettings.from_config(resolved_config)
    database = StorageDatabase(settings.storage_path)
    repository = DocumentRepository(database)
    file_storage = OriginalFileStorage(settings.originals_path)
    return DocumentStorageService(settings, repository, file_storage)


def _validate_original_filename(original_filename: str) -> str:
    if not isinstance(original_filename, str) or not original_filename.strip():
        raise DocumentValidationError("Original filename is required")
    if "\x00" in original_filename or "/" in original_filename or "\\" in original_filename:
        raise DocumentValidationError("Original filename must not contain a path")
    filename = Path(original_filename)
    if filename.name != original_filename or original_filename in {".", ".."}:
        raise DocumentValidationError("Original filename is invalid")
    return filename.suffix.lower()


def _guess_mime_type(original_filename: str) -> str:
    guessed_type, _ = mimetypes.guess_type(original_filename)
    return guessed_type or "application/octet-stream"
