"""Atomic original-file storage with path containment checks."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile
from collections.abc import Iterable
from uuid import uuid4

from src.storage.exceptions import DocumentValidationError


class OriginalFileStorage:
    """Store original files using generated UUID-based filenames."""

    def __init__(self, originals_path: str | Path) -> None:
        self.originals_path = Path(originals_path)

    def write_bytes(self, stored_filename: str, content: bytes) -> Path:
        """Write one file atomically and remove temporary data after failure."""
        destination = self.resolve_stored_path(stored_filename)
        self.originals_path.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=self.originals_path,
                prefix=".upload-",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, destination)
            return destination
        except OSError:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise

    def write_chunks(
        self,
        stored_filename: str,
        chunks: Iterable[bytes],
        max_size_bytes: int,
    ) -> tuple[Path, int, str]:
        """Write upload chunks atomically and return size with SHA-256."""
        destination = self.resolve_stored_path(stored_filename)
        self.originals_path.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        digest = hashlib.sha256()
        size_bytes = 0
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=self.originals_path,
                prefix=".upload-",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                for chunk in chunks:
                    if not isinstance(chunk, bytes):
                        raise DocumentValidationError("Upload chunks must be bytes")
                    size_bytes += len(chunk)
                    if size_bytes > max_size_bytes:
                        raise DocumentValidationError(
                            "Upload exceeds its permitted size"
                        )
                    temporary_file.write(chunk)
                    digest.update(chunk)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, destination)
            return destination, size_bytes, digest.hexdigest()
        except Exception:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise

    def read_bytes(self, stored_filename: str) -> bytes:
        """Read an original file after validating its contained path."""
        return self.resolve_stored_path(stored_filename).read_bytes()

    def remove(self, stored_filename: str) -> None:
        """Remove a newly written file during metadata rollback only."""
        self.resolve_stored_path(stored_filename).unlink(missing_ok=True)

    def total_size_bytes(self) -> int:
        """Measure all physical original files, including soft-deleted documents."""
        if not self.originals_path.is_dir():
            return 0
        return sum(
            path.stat().st_size
            for path in self.originals_path.rglob("*")
            if path.is_file()
        )

    def new_filename(self, suffix: str) -> str:
        """Return a generated UUID filename preserving the validated extension."""
        return f"{uuid4()}{suffix.lower()}"

    def resolve_stored_path(self, stored_filename: str) -> Path:
        """Return an original-file path only when it stays inside storage."""
        if Path(stored_filename).name != stored_filename:
            raise DocumentValidationError("Stored filename must not contain a path")
        root = self.originals_path.resolve()
        candidate = (root / stored_filename).resolve()
        if candidate.parent != root:
            raise DocumentValidationError("Stored path escapes original file storage")
        return candidate
