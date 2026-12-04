"""Storage-specific settings derived from validated project configuration."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class StorageSettings:
    """Non-sensitive limits and paths for document storage."""

    storage_path: Path
    originals_directory: str
    allowed_extensions: frozenset[str]
    max_file_size_bytes: int
    max_active_documents: int
    max_storage_bytes: int
    upload_chunk_size_bytes: int

    @property
    def originals_path(self) -> Path:
        """Return the path containing original uploaded files."""
        return self.storage_path / self.originals_directory

    @classmethod
    def from_config(cls, config: Mapping[str, Mapping[str, Any]]) -> "StorageSettings":
        """Create storage settings from the validated application section."""
        application_config = config["application"]
        return cls(
            storage_path=Path(str(application_config["storage_path"])),
            originals_directory=str(application_config["originals_directory"]),
            allowed_extensions=frozenset(
                str(extension).lower()
                for extension in application_config["allowed_extensions"]
            ),
            max_file_size_bytes=int(application_config["max_file_size_bytes"]),
            max_active_documents=int(application_config["max_active_documents"]),
            max_storage_bytes=int(application_config["max_storage_bytes"]),
            upload_chunk_size_bytes=int(application_config["upload_chunk_size_bytes"]),
        )
