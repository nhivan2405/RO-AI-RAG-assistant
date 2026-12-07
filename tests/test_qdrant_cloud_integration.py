import os
import re
import tempfile
import unittest
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values
from qdrant_client import QdrantClient

from src.chunking.chunker import Chunk
from src.vectordb.vector_store import PersistentVectorStore


COLLECTION_PREFIX = "ro_ai_cloud_test_"
_TEST_HOST_MARKERS = {"test", "testing", "staging", "sandbox"}
_PRODUCTION_HOST_MARKERS = {"prod", "production", "live"}


def _load_cloud_test_credentials() -> tuple[str | None, str | None]:
    file_values = dotenv_values(".env")
    keys = (
        "QDRANT_CLOUD_TEST_URL",
        "QDRANT_CLOUD_TEST_API_KEY",
        "QDRANT_URL",
        "QDRANT_API_KEY",
    )
    values = {
        key: os.environ[key] if key in os.environ else file_values.get(key)
        for key in keys
    }
    return _resolve_cloud_credentials(values)


def _resolve_cloud_credentials(
    environ: dict[str, str],
) -> tuple[str | None, str | None]:
    url = environ.get("QDRANT_CLOUD_TEST_URL")
    api_key = environ.get("QDRANT_CLOUD_TEST_API_KEY")
    if url and url == environ.get("QDRANT_URL"):
        url = None
    if api_key and api_key == environ.get("QDRANT_API_KEY"):
        api_key = None
    return url, api_key


def _is_safe_cloud_test_endpoint(url: str | None) -> bool:
    if not url:
        return False
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        parsed.port
    except ValueError:
        return False
    if (
        parsed.scheme != "https"
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        return False

    labels = hostname.lower().rstrip(".").split(".")
    label_tokens = {
        token
        for label in labels
        for token in re.split(r"[-_]", label)
    }
    if label_tokens & _PRODUCTION_HOST_MARKERS:
        return False
    return bool(label_tokens & _TEST_HOST_MARKERS)


def _has_cloud_credentials(url: str | None, api_key: str | None) -> bool:
    return bool(
        _is_safe_cloud_test_endpoint(url)
        and api_key
        and api_key.strip()
        and api_key != "YOUR_QDRANT_API_KEY_HERE"
    )


CLOUD_URL, CLOUD_API_KEY = _load_cloud_test_credentials()


@unittest.skipUnless(
    _has_cloud_credentials(CLOUD_URL, CLOUD_API_KEY),
    "Set QDRANT_CLOUD_TEST_URL and QDRANT_CLOUD_TEST_API_KEY to run Cloud integration",
)
# Collection ngẫu nhiên cô lập kiểm tra persistence mà không dùng dữ liệu học tập.
class QdrantCloudIntegrationTest(unittest.TestCase):
    def test_indexes_searches_and_persists_in_isolated_collection(self):
        collection_name = f"ro_ai_cloud_test_{uuid.uuid4().hex}"
        vector = [1.0, 0.0, 0.0, 0.0]
        chunk = Chunk(
            "Public Cloud test content",
            "cloud-test.txt",
            1,
            "cloud:p1:c0",
        )
        with tempfile.TemporaryDirectory() as directory:
            store = self._create_store(directory, collection_name)
            reopened = None
            store_closed = False
            try:
                self.assertEqual(store.index_chunks([chunk], [vector]), 1)
                self.assertEqual(
                    store.search(vector, top_k=1)[0]["chunk_id"], chunk.chunk_id
                )
                store.close()
                store_closed = True

                reopened = self._create_store(directory, collection_name)
                self.assertEqual(
                    reopened.search(vector, top_k=1)[0]["source"], chunk.source
                )
            finally:
                try:
                    self._cleanup_collection(collection_name)
                finally:
                    try:
                        if reopened is not None:
                            reopened.close()
                    finally:
                        if not store_closed:
                            store.close()

    @staticmethod
    def _cleanup_collection(collection_name: str) -> None:
        _validate_test_collection_name(collection_name)
        client = QdrantClient(url=CLOUD_URL, api_key=CLOUD_API_KEY)
        try:
            if client.collection_exists(collection_name):
                client.delete_collection(collection_name)
        finally:
            client.close()

    @staticmethod
    def _create_store(directory: str, collection_name: str) -> PersistentVectorStore:
        _validate_test_collection_name(collection_name)
        return PersistentVectorStore(
            storage_path="unused-by-cloud",
            metadata_path=Path(directory),
            collection_name=collection_name,
            model_name="cloud-test-model",
            vector_dimension=4,
            backend="cloud",
            url=CLOUD_URL,
            api_key=CLOUD_API_KEY,
        )


def _validate_test_collection_name(collection_name: str) -> None:
    if not collection_name.startswith(COLLECTION_PREFIX):
        raise ValueError("Cloud integration may access only its test collection namespace")
