from copy import deepcopy
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.auth.exceptions import InvalidSessionError
from src.auth.service import create_authentication_service
from src.storage.database import SCHEMA_VERSION
from src.config import load_config
from src.storage.document_service import create_document_storage
from src.storage.exceptions import StorageLimitError


# Kiểm tra account, session và quyền sở hữu không cần API upload.
class AuthenticationTest(unittest.TestCase):
    def test_register_login_current_user_and_logout(self):
        with tempfile.TemporaryDirectory() as directory:
            client = TestClient(create_app(self._config(directory)))

            register_response = client.post(
                "/api/auth/register",
                json={"email": "Student@Example.com", "password": "secure-pass-123"},
            )
            login_response = client.post(
                "/api/auth/login",
                json={"email": "student@example.com", "password": "secure-pass-123"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            current_user_response = client.get("/api/auth/me", headers=headers)
            logout_response = client.post("/api/auth/logout", headers=headers)
            revoked_response = client.get("/api/auth/me", headers=headers)

            self.assertEqual(register_response.status_code, 201)
            self.assertEqual(register_response.json()["email"], "student@example.com")
            self.assertEqual(login_response.status_code, 200)
            self.assertNotEqual(token, "secure-pass-123")
            self.assertEqual(current_user_response.status_code, 200)
            self.assertEqual(logout_response.status_code, 204)
            self.assertEqual(revoked_response.status_code, 401)

    def test_rejects_duplicate_registration_and_invalid_login(self):
        with tempfile.TemporaryDirectory() as directory:
            client = TestClient(create_app(self._config(directory)))
            payload = {"email": "student@example.com", "password": "secure-pass-123"}
            client.post("/api/auth/register", json=payload)

            duplicate_response = client.post("/api/auth/register", json=payload)
            login_response = client.post(
                "/api/auth/login",
                json={"email": "student@example.com", "password": "wrong-password"},
            )
            anonymous_response = client.get("/api/auth/me")

            self.assertEqual(duplicate_response.status_code, 400)
            self.assertEqual(login_response.status_code, 401)
            self.assertEqual(anonymous_response.status_code, 401)

    def test_session_persists_without_storing_the_raw_token(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self._config(directory)
            first_service = create_authentication_service(config)
            first_service.register("student@example.com", "secure-pass-123")
            _, token, _ = first_service.login("student@example.com", "secure-pass-123")

            restarted_service = create_authentication_service(config)
            user = restarted_service.current_user(token)
            database_path = Path(directory) / "app.db"
            database_content = database_path.read_bytes()

            self.assertEqual(user.email, "student@example.com")
            self.assertNotIn(token.encode("utf-8"), database_content)
            restarted_service.logout(token)
            with self.assertRaises(InvalidSessionError):
                restarted_service.current_user(token)

    def test_document_access_duplicate_detection_and_limits_are_user_scoped(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self._config(directory)
            config["application"]["max_active_documents"] = 1
            auth_service = create_authentication_service(config)
            first_user = auth_service.register("first@example.com", "secure-pass-123")
            second_user = auth_service.register("second@example.com", "secure-pass-123")
            storage_service = create_document_storage(config)

            first_document = storage_service.store_document(
                "guide.txt", b"same content", owner_id=first_user.id
            )
            second_document = storage_service.store_document(
                "guide.txt", b"same content", owner_id=second_user.id
            )

            self.assertIsNone(storage_service.get_document(first_document.id, second_user.id))
            self.assertEqual(
                storage_service.get_document(second_document.id, second_user.id).owner_id,
                second_user.id,
            )
            with self.assertRaises(StorageLimitError):
                storage_service.store_document(
                    "another.txt", b"different content", owner_id=first_user.id
                )

    def test_migrates_existing_documents_without_assigning_an_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "app.db"
            self._create_version_one_database(database_path)

            service = create_authentication_service(self._config(directory))
            user = service.register("student@example.com", "secure-pass-123")
            storage_service = create_document_storage(self._config(directory))
            legacy_document = storage_service.get_document("legacy-document")

            self.assertEqual(
                storage_service.repository.database.schema_version(), SCHEMA_VERSION
            )
            self.assertIsNotNone(legacy_document)
            self.assertIsNone(legacy_document.owner_id)
            self.assertIsNone(storage_service.get_document("legacy-document", user.id))

    @staticmethod
    def _config(directory: str) -> dict:
        config = deepcopy(load_config())
        config["application"]["storage_path"] = directory
        return config

    @staticmethod
    def _create_version_one_database(database_path: Path) -> None:
        connection = sqlite3.connect(database_path)
        try:
            connection.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
            connection.execute("INSERT INTO schema_version (version) VALUES (1)")
            connection.execute(
                """
                CREATE TABLE documents (
                    id TEXT PRIMARY KEY,
                    original_filename TEXT NOT NULL,
                    stored_filename TEXT NOT NULL UNIQUE,
                    relative_path TEXT NOT NULL UNIQUE,
                    sha256 TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    error_code TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    deleted_at TEXT
                )
                """
            )
            connection.execute(
                """
                INSERT INTO documents (
                    id, original_filename, stored_filename, relative_path, sha256,
                    mime_type, size_bytes, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "legacy-document",
                    "legacy.txt",
                    "legacy.txt",
                    "originals/legacy.txt",
                    "a" * 64,
                    "text/plain",
                    1,
                    "stored",
                    "2026-01-01T00:00:00+00:00",
                    "2026-01-01T00:00:00+00:00",
                ),
            )
            connection.commit()
        finally:
            connection.close()
