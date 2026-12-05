import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.storage.config import StorageSettings
from src.storage.database import SCHEMA_VERSION, StorageDatabase
from src.storage.document_service import DocumentStorageService
from src.storage.exceptions import (
    DocumentValidationError,
    DuplicateContentError,
    StorageLimitError,
)
from src.storage.file_storage import OriginalFileStorage
from src.storage.models import DocumentRecord, DocumentStatus
from src.storage.repository import DocumentRepository


# Kiểm tra metadata và file gốc vẫn an toàn trước khi có API upload.
class DocumentStorageTest(unittest.TestCase):
    def test_persists_metadata_and_file_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(directory)
            stored = service.store_document("handbook.txt", b"Noi dung hoc tap")

            restarted_service = self._create_service(directory)
            restored = restarted_service.get_document(stored.id)

            self.assertIsNotNone(restored)
            self.assertEqual(restored.original_filename, "handbook.txt")
            self.assertEqual(restored.sha256, stored.sha256)
            self.assertEqual(
                restarted_service.file_storage.read_bytes(restored.stored_filename),
                b"Noi dung hoc tap",
            )
            self.assertEqual(
                restarted_service.repository.database.schema_version(), SCHEMA_VERSION
            )
            self.assertTrue(restarted_service.repository.database.foreign_keys_enabled())

    def test_duplicate_filenames_receive_distinct_uuid_storage_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(directory)
            first = service.store_document("guide.txt", b"first version")
            second = service.store_document("guide.txt", b"second version")

            self.assertNotEqual(first.id, second.id)
            self.assertNotEqual(first.stored_filename, second.stored_filename)
            self.assertEqual(first.original_filename, second.original_filename)
            self.assertTrue(
                service.file_storage.resolve_stored_path(first.stored_filename).is_file()
            )
            self.assertTrue(
                service.file_storage.resolve_stored_path(second.stored_filename).is_file()
            )

    def test_rejects_duplicate_active_content_without_new_file(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(directory)
            first = service.store_document("first.txt", b"same content")

            with self.assertRaises(DuplicateContentError) as context:
                service.store_document("second.txt", b"same content")

            self.assertEqual(context.exception.document_id, first.id)
            self.assertEqual(service.file_storage.total_size_bytes(), len(b"same content"))

    def test_enforces_file_active_document_and_physical_storage_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(
                directory,
                max_file_size_bytes=3,
                max_active_documents=1,
                max_storage_bytes=3,
            )

            with self.assertRaises(StorageLimitError):
                service.store_document("large.txt", b"1234")

            stored = service.store_document("small.txt", b"123")
            with self.assertRaises(StorageLimitError):
                service.store_document("another.txt", b"1")

            self.assertTrue(service.soft_delete_document(stored.id))
            with self.assertRaises(StorageLimitError):
                service.store_document("retained.txt", b"1")

    def test_rejects_invalid_paths_and_unsupported_extensions(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(directory)

            with self.assertRaises(DocumentValidationError):
                service.store_document("../escape.txt", b"unsafe")
            with self.assertRaises(DocumentValidationError):
                service.store_document("unsafe.exe", b"unsupported")
            with self.assertRaises(DocumentValidationError):
                service.file_storage.resolve_stored_path("../escape.txt")

    def test_cleans_new_file_when_metadata_transaction_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(directory)

            with patch.object(
                service.repository,
                "create",
                side_effect=sqlite3.IntegrityError("metadata failure"),
            ):
                with self.assertRaises(sqlite3.IntegrityError):
                    service.store_document("rollback.txt", b"safe content")

            self.assertEqual(service.file_storage.total_size_bytes(), 0)

    def test_streaming_storage_enforces_limits_and_reuses_duplicate(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(
                directory,
                max_file_size_bytes=8,
                max_storage_bytes=8,
            )
            chunks = [b"abc", b"def", b"ghi"]

            with self.assertRaises(StorageLimitError):
                service.store_or_reuse_stream_document("large.txt", chunks)

            document, reused = service.store_or_reuse_stream_document(
                "stream.txt", [b"abc", b"def"]
            )
            duplicate, duplicate_reused = service.store_or_reuse_stream_document(
                "copy.txt", [b"abc", b"def"]
            )

            self.assertFalse(reused)
            self.assertTrue(duplicate_reused)
            self.assertEqual(document.id, duplicate.id)
            self.assertEqual(service.file_storage.total_size_bytes(), 6)

    def test_streaming_write_cleans_temporary_file_after_disk_error(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(directory)
            with patch("src.storage.file_storage.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    service.store_or_reuse_stream_document("disk.txt", [b"content"])

            self.assertEqual(service.file_storage.total_size_bytes(), 0)

    def test_database_transaction_rolls_back_uncommitted_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self._create_service(directory)
            database = service.repository.database
            document = self._document_record()
            database.initialize()

            with self.assertRaises(RuntimeError):
                with database.transaction() as connection:
                    connection.execute(
                        """
                        INSERT INTO documents (
                            id, original_filename, stored_filename, relative_path, sha256,
                            mime_type, size_bytes, status, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            document.id,
                            document.original_filename,
                            document.stored_filename,
                            document.relative_path,
                            document.sha256,
                            document.mime_type,
                            document.size_bytes,
                            document.status.value,
                            document.created_at.isoformat(),
                            document.updated_at.isoformat(),
                        ),
                    )
                    raise RuntimeError("rollback")

            self.assertIsNone(service.get_document(document.id))

    @staticmethod
    def _create_service(
        directory: str,
        max_file_size_bytes: int = 20 * 1024 * 1024,
        max_active_documents: int = 50,
        max_storage_bytes: int = 500 * 1024 * 1024,
    ) -> DocumentStorageService:
        settings = StorageSettings(
            storage_path=Path(directory),
            originals_directory="originals",
            allowed_extensions=frozenset({".txt", ".pdf", ".docx", ".md"}),
            max_file_size_bytes=max_file_size_bytes,
            max_active_documents=max_active_documents,
            max_storage_bytes=max_storage_bytes,
            upload_chunk_size_bytes=1024 * 1024,
        )
        database = StorageDatabase(settings.storage_path)
        repository = DocumentRepository(database)
        return DocumentStorageService(
            settings,
            repository,
            OriginalFileStorage(settings.originals_path),
        )

    @staticmethod
    def _document_record() -> DocumentRecord:
        from datetime import datetime, timezone

        timestamp = datetime.now(timezone.utc)
        return DocumentRecord(
            id="transaction-test-id",
            owner_id=None,
            original_filename="transaction.txt",
            stored_filename="transaction.txt",
            relative_path="originals/transaction.txt",
            sha256="a" * 64,
            mime_type="text/plain",
            size_bytes=1,
            status=DocumentStatus.STORED,
            error_code=None,
            error_message=None,
            index_chunk_count=0,
            indexed_at=None,
            created_at=timestamp,
            updated_at=timestamp,
            deleted_at=None,
        )
