import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import load_config


# Kiểm tra API khởi động mà không tạo index hoặc gọi dịch vụ bên ngoài.
class ApiTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app(load_config()))

    def test_health_returns_non_sensitive_local_readiness(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "ok",
                "service": "ro-ai-rag-api",
                "vector_backend": "local",
                "vector_collection": "rag_app_minilm_v1",
            },
        )

    def test_openapi_and_swagger_are_available(self):
        openapi_response = self.client.get("/openapi.json")
        docs_response = self.client.get("/docs")

        self.assertEqual(openapi_response.status_code, 200)
        self.assertIn("/api/health", openapi_response.json()["paths"])
        self.assertEqual(docs_response.status_code, 200)

    def test_unknown_route_returns_json_error(self):
        response = self.client.get("/api/unknown")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Not Found"})

    def test_factory_uses_configuration_without_rag_initialization(self):
        with patch("src.api.app.load_config", return_value=load_config()):
            app = create_app()

        self.assertEqual(app.state.api_settings.vector_collection_name, "rag_app_minilm_v1")
