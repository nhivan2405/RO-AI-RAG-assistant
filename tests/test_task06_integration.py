"""Exercise the authenticated API against isolated SQLite and Qdrant Local storage."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import traceback
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import load_config
from src.vectordb.connection import create_qdrant_client
from src.vectordb.vector_store import PersistentVectorStore


class FixedEmbedder:
    expected_dimension = 384

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0] + [0.0] * 383


class Task06IntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.config = deepcopy(load_config())
        self.config["application"]["storage_path"] = self.directory.name
        self.config["application"]["vector_storage_path"] = str(Path(self.directory.name) / "vectors")
        self.client = self._client()

    def tearDown(self) -> None:
        self.client.close()
        self.directory.cleanup()

    def _client(self) -> TestClient:
        app = create_app(self.config)
        app.state.document_index_service.embedder_factory = FixedEmbedder
        app.state.chat_service.embedder_factory = FixedEmbedder
        app.state.chat_service.answer_generator = lambda question, context: "Câu trả lời từ evidence [1]"
        return TestClient(app)

    def _account(self, email: str) -> dict[str, str]:
        password = "isolated-test-password"
        self.assertEqual(self.client.post("/api/auth/register", json={"email": email, "password": password}).status_code, 201)
        login = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(login.status_code, 200)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    def _upload(self, headers: dict[str, str], name: str, content: bytes):
        return self.client.post("/api/documents", headers=headers, files={"file": (name, content, "text/plain")})

    def _store(self) -> PersistentVectorStore:
        path = self.config["application"]["vector_storage_path"]
        return PersistentVectorStore(path, self.config["application"]["vector_collection_name"], self.config["models"]["embedding"], 384, metadata_path=path)

    def test_full_workflow_restart_and_two_user_isolation(self) -> None:
        first = self._account("first@example.com")
        second = self._account("second@example.com")
        self.assertEqual(self.client.get("/api/documents").status_code, 401)
        first_upload = self._upload(first, "guide.txt", b"Private study evidence for first student.")
        first_id = first_upload.json()["document"]["id"]
        self.assertEqual(first_upload.status_code, 200)
        self.assertFalse(first_upload.json()["reused"])
        self.assertTrue(self._upload(first, "copy.txt", b"Private study evidence for first student.").json()["reused"])
        second_upload = self._upload(second, "guide.txt", b"Private study evidence for first student.")
        second_id = second_upload.json()["document"]["id"]
        self.assertNotEqual(first_id, second_id)
        self.assertFalse(second_upload.json()["reused"])

        indexed = self.client.post(f"/api/documents/{first_id}/index", headers=first)
        self.assertEqual(indexed.status_code, 200)
        self.assertEqual(indexed.json()["document"]["status"], "indexed")
        self.assertEqual(self.client.post(f"/api/documents/{second_id}/index", headers=second).status_code, 200)
        self.assertTrue(self.client.post(f"/api/documents/{first_id}/index", headers=first).json()["reused"])
        self.assertEqual(self.client.post(f"/api/documents/{first_id}/index", headers=second).status_code, 404)
        self.assertEqual(self.client.get(f"/api/documents/{first_id}", headers=second).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/documents/{first_id}", headers=second).status_code, 404)
        self.assertEqual(len(self.client.get("/api/documents", headers=first).json()["documents"]), 1)
        self.assertEqual(len(self.client.get("/api/documents", headers=second).json()["documents"]), 1)

        store = self._store()
        try:
            first_user = self.client.get("/api/auth/me", headers=first).json()["id"]
            second_user = self.client.get("/api/auth/me", headers=second).json()["id"]
            self.assertEqual(len(store.search_documents([1.0] + [0.0] * 383, 5, first_user, [first_id])), 1)
            self.assertEqual(store.search_documents([1.0] + [0.0] * 383, 5, second_user, [first_id]), [])
            self.assertEqual(len(store.search_documents([1.0] + [0.0] * 383, 5, second_user, [second_id])), 1)
            self.assertEqual(store.search_documents([1.0] + [0.0] * 383, 5, first_user, [second_id]), [])
        finally:
            store.close()

        chat = self.client.post("/api/conversations/chat", headers=first, json={"question": "What does the guide say?", "document_ids": [first_id]})
        self.assertEqual(chat.status_code, 200)
        conversation_id = chat.json()["conversation"]["id"]
        citation = chat.json()["assistant_message"]["citations"][0]
        self.assertEqual(citation["document_id"], first_id)
        self.assertEqual(citation["filename"], "guide.txt")
        self.assertEqual(chat.json()["assistant_message"]["retrieved_chunk_count"], 1)
        summary = self.client.post(
            "/api/conversations/chat",
            headers=first,
            json={"question": "Tóm tắt tài liệu theo các mục chính", "document_ids": [first_id]},
        )
        self.assertEqual(summary.status_code, 200)
        self.assertGreater(summary.json()["assistant_message"]["retrieved_chunk_count"], 0)
        self.assertEqual(self.client.post("/api/conversations/chat", headers=second, json={"question": "Read it", "document_ids": [first_id]}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/conversations/{conversation_id}", headers=second).status_code, 404)
        follow = self.client.post("/api/conversations/chat", headers=first, json={"question": "Explain that", "document_ids": [first_id], "conversation_id": conversation_id})
        self.assertEqual(follow.status_code, 200)
        self.assertEqual(follow.json()["conversation"]["id"], conversation_id)

        self.client.close()
        self.client = self._client()
        history = self.client.get(f"/api/conversations/{conversation_id}", headers=first)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json()["messages"]), 4)
        self.assertEqual(history.json()["messages"][1]["citations"][0]["document_id"], first_id)
        self.assertEqual(history.json()["messages"][1]["retrieved_chunk_count"], 1)
        self.assertTrue(list((Path(self.directory.name) / "originals").iterdir()))
        reopened = self._store()
        try:
            self.assertEqual(len(reopened.search_documents([1.0] + [0.0] * 383, 5, first_user, [first_id])), 1)
        finally:
            reopened.close()

        self.assertEqual(self.client.delete(f"/api/documents/{first_id}", headers=first).status_code, 204)
        self.assertEqual(self.client.get(f"/api/documents/{first_id}", headers=first).status_code, 404)
        retained = list((Path(self.directory.name) / "originals").iterdir())
        self.assertEqual(len(retained), 2)
        after_delete = self._store()
        try:
            self.assertEqual(after_delete.search_documents([1.0] + [0.0] * 383, 5, first_user, [first_id]), [])
            self.assertEqual(len(after_delete.search_documents([1.0] + [0.0] * 383, 5, second_user, [second_id])), 1)
        finally:
            after_delete.close()
        self.assertEqual(self.client.post("/api/conversations/chat", headers=first, json={"question": "Deleted?", "document_ids": [first_id]}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/conversations/{conversation_id}", headers=second).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/conversations/{conversation_id}", headers=first).status_code, 204)
        self.assertEqual(self.client.post("/api/auth/logout", headers=first).status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me", headers=first).status_code, 401)

    def test_invalid_upload_quota_and_expired_session(self) -> None:
        self.config["application"]["max_file_size_bytes"] = 8
        self.config["application"]["max_active_documents"] = 1
        self.config["application"]["max_storage_bytes"] = 12
        self.client.close()
        self.client = self._client()
        headers = self._account("limits@example.com")
        self.assertEqual(self._upload(headers, "bad.exe", b"123").status_code, 400)
        self.assertEqual(self._upload(headers, "large.txt", b"123456789").status_code, 413)
        self.assertEqual(self._upload(headers, "one.txt", b"12345678").status_code, 200)
        self.assertEqual(self._upload(headers, "two.txt", b"abc").status_code, 413)
        self.config["application"]["max_active_documents"] = 2
        self.client.close()
        self.client = self._client()
        self.assertEqual(self._upload(headers, "physical.txt", b"abcde").status_code, 413)
        token = headers["Authorization"].split()[1]
        from src.auth.security import hash_token

        connection = sqlite3.connect(Path(self.directory.name) / "app.db")
        try:
            connection.execute("UPDATE sessions SET expires_at = ? WHERE token_hash = ?", ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(), hash_token(token)))
            connection.commit()
        finally:
            connection.close()
        self.assertEqual(self.client.get("/api/documents", headers=headers).status_code, 401)

    def test_cors_authorization_preflight(self) -> None:
        response = self.client.options("/api/documents", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:5173")
        self.assertIn("Authorization", response.headers["access-control-allow-headers"])
        blocked = self.client.options("/api/documents", headers={"Origin": "https://example.com", "Access-Control-Request-Method": "GET"})
        self.assertNotIn("access-control-allow-origin", blocked.headers)


class CloudCredentialSafetyTest(unittest.TestCase):
    def test_cloud_exception_does_not_render_credential(self) -> None:
        marker = "SENTINEL_PRIVATE_TOKEN"
        with patch("src.vectordb.connection.QdrantClient") as client_factory:
            client_factory.return_value.get_collections.side_effect = RuntimeError(marker)
            try:
                create_qdrant_client("cloud", "unused", "https://example.com", marker)
            except RuntimeError as error:
                rendered = "".join(traceback.format_exception(error))
            else:
                self.fail("Cloud readiness should fail")
        self.assertNotIn(marker, rendered)
        self.assertIn("Qdrant Cloud server is unavailable", rendered)
