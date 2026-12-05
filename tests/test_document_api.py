from copy import deepcopy
import tempfile
import unittest

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import load_config


# Kiểm tra API upload chỉ truy cập metadata của đúng người dùng đăng nhập.
class DocumentApiTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        config = deepcopy(load_config())
        config["application"]["storage_path"] = self.directory.name
        config["application"]["vector_storage_path"] = f"{self.directory.name}/vectors"
        self.client = TestClient(create_app(config))

    def tearDown(self):
        self.directory.cleanup()

    def test_upload_list_detail_duplicate_reuse_and_soft_delete(self):
        first_headers = self._register_and_login("first@example.com")
        upload_response = self.client.post(
            "/api/documents",
            headers=first_headers,
            files={"file": ("guide.txt", b"Noi dung tai lieu", "text/plain")},
        )
        document_id = upload_response.json()["document"]["id"]
        duplicate_response = self.client.post(
            "/api/documents",
            headers=first_headers,
            files={"file": ("copy.txt", b"Noi dung tai lieu", "text/plain")},
        )
        list_response = self.client.get("/api/documents", headers=first_headers)
        detail_response = self.client.get(
            f"/api/documents/{document_id}", headers=first_headers
        )
        delete_response = self.client.delete(
            f"/api/documents/{document_id}", headers=first_headers
        )

        self.assertEqual(upload_response.status_code, 200)
        self.assertFalse(upload_response.json()["reused"])
        self.assertTrue(duplicate_response.json()["reused"])
        self.assertEqual(len(list_response.json()["documents"]), 1)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(delete_response.status_code, 204)
        self.assertEqual(
            self.client.get(f"/api/documents/{document_id}", headers=first_headers).status_code,
            404,
        )

    def test_rejects_cross_user_document_access(self):
        first_headers = self._register_and_login("first@example.com")
        second_headers = self._register_and_login("second@example.com")
        upload_response = self.client.post(
            "/api/documents",
            headers=first_headers,
            files={"file": ("private.txt", b"Rieng tu", "text/plain")},
        )
        document_id = upload_response.json()["document"]["id"]

        self.assertEqual(
            self.client.get(f"/api/documents/{document_id}", headers=second_headers).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/api/documents/{document_id}", headers=second_headers).status_code,
            404,
        )

    def test_uploads_markdown_and_reuses_identical_content(self):
        headers = self._register_and_login("markdown@example.com")
        first = self.client.post("/api/documents", headers=headers, files={"file": ("guide.md", b"# Study\n\nText", "text/markdown")})
        repeated = self.client.post("/api/documents", headers=headers, files={"file": ("copy.md", b"# Study\n\nText", "text/markdown")})
        self.assertEqual(first.status_code, 200)
        self.assertTrue(repeated.json()["reused"])

    def _register_and_login(self, email: str) -> dict[str, str]:
        password = "secure-pass-123"
        self.client.post(
            "/api/auth/register", json={"email": email, "password": password}
        )
        response = self.client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        return {"Authorization": f"Bearer {response.json()['access_token']}"}
