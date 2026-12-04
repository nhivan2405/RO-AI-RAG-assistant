"""Explicit errors for document metadata and original-file storage."""


class StorageError(RuntimeError):
    """Base error for application document storage."""


class DocumentValidationError(StorageError):
    """Raised when document metadata or content is unsafe or unsupported."""


class StorageLimitError(StorageError):
    """Raised when a configured document storage limit would be exceeded."""


class DuplicateContentError(StorageError):
    """Raised when active metadata already has the same content hash."""

    def __init__(self, document_id: str) -> None:
        super().__init__("An active document with identical content already exists")
        self.document_id = document_id
