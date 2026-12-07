import unittest
from unittest.mock import patch

from tests.test_qdrant_cloud_integration import (
    QdrantCloudIntegrationTest,
    _has_cloud_credentials,
    _is_safe_cloud_test_endpoint,
    _resolve_cloud_credentials,
)


# Bảo vệ ưu tiên biến test trước credential chuẩn từ môi trường.
class QdrantCloudTestConfigurationTest(unittest.TestCase):
    def test_test_variables_override_standard_environment_variables(self):
        url, api_key = _resolve_cloud_credentials(
            {
                "QDRANT_CLOUD_TEST_URL": "https://test.cloud.qdrant.io",
                "QDRANT_CLOUD_TEST_API_KEY": "test-key",
                "QDRANT_URL": "https://default.cloud.qdrant.io",
                "QDRANT_API_KEY": "default-key",
            }
        )

        self.assertEqual(url, "https://test.cloud.qdrant.io")
        self.assertEqual(api_key, "test-key")

    def test_standard_credentials_do_not_enable_cloud_integration(self):
        url, api_key = _resolve_cloud_credentials(
            {
                "QDRANT_URL": "https://default.cloud.qdrant.io",
                "QDRANT_API_KEY": "default-key",
            }
        )

        self.assertIsNone(url)
        self.assertIsNone(api_key)

    def test_application_credentials_cannot_be_reused_as_test_credentials(self):
        url, api_key = _resolve_cloud_credentials(
            {
                "QDRANT_CLOUD_TEST_URL": "https://test.cloud.qdrant.io",
                "QDRANT_CLOUD_TEST_API_KEY": "same-key",
                "QDRANT_URL": "https://test.cloud.qdrant.io",
                "QDRANT_API_KEY": "same-key",
            }
        )

        self.assertIsNone(url)
        self.assertIsNone(api_key)

    def test_rejects_missing_malformed_and_production_endpoints(self):
        for endpoint in (
            None,
            "not a URL",
            "http://test.cloud.qdrant.io",
            "https://prod.cloud.qdrant.io",
            "https://test-prod.cloud.qdrant.io",
            "https://user:secret@test.cloud.qdrant.io",
            "https://test.cloud.qdrant.io/private",
            "https://test.cloud.qdrant.io?key=secret",
            "https://test.cloud.qdrant.io:invalid",
        ):
            with self.subTest(endpoint=endpoint):
                self.assertFalse(_is_safe_cloud_test_endpoint(endpoint))

    def test_accepts_only_explicit_test_designated_https_endpoint(self):
        self.assertTrue(_is_safe_cloud_test_endpoint("https://staging.cloud.qdrant.io"))
        self.assertFalse(
            _has_cloud_credentials("https://test.cloud.qdrant.io", None)
        )
        self.assertFalse(
            _has_cloud_credentials(
                "https://test.cloud.qdrant.io", "YOUR_QDRANT_API_KEY_HERE"
            )
        )
        self.assertTrue(
            _has_cloud_credentials("https://test.cloud.qdrant.io", "test-key")
        )

    @patch("tests.test_qdrant_cloud_integration.QdrantClient")
    def test_cleanup_rejects_collection_outside_test_namespace(self, client_class):
        with self.assertRaisesRegex(ValueError, "test collection namespace"):
            QdrantCloudIntegrationTest._cleanup_collection("student_data")

        client_class.assert_not_called()
