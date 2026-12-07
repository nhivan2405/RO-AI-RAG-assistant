import os
import tempfile
import unittest
import uuid
from pathlib import Path

from qdrant_client import QdrantClient

from src.chunking.chunker import Chunk
from src.vectordb.vector_store import PersistentVectorStore


DOCKER_URL = os.getenv("QDRANT_DOCKER_TEST_URL")


@unittest.skipUnless(DOCKER_URL, "Set QDRANT_DOCKER_TEST_URL to run Docker integration")
# Chỉ chạy khi endpoint Docker được cấp rõ ràng để tránh chạm production.
class QdrantDockerIntegrationTest(unittest.TestCase):
    def test_indexes_searches_and_persists(self):
        collection_name = f"qdrant_docker_test_{uuid.uuid4().hex}"
        vector = [1.0, 0.0, 0.0, 0.0]
        chunks = [
            Chunk(
                "Tài liệu được chọn",
                "selected.txt",
                1,
                "docker:selected:c0",
                user_id="test-user",
                document_id="test-document",
                filename="selected.txt",
                chunk_index=0,
            ),
            Chunk(
                "Tài liệu khác của cùng người dùng",
                "other.txt",
                1,
                "docker:other-document:c0",
                user_id="test-user",
                document_id="other-document",
                filename="other.txt",
                chunk_index=0,
            ),
            Chunk(
                "Tài liệu của người dùng khác",
                "foreign.txt",
                1,
                "docker:other-user:c0",
                user_id="other-user",
                document_id="test-document",
                filename="foreign.txt",
                chunk_index=0,
            ),
        ]
        vectors = [vector, vector, vector]
        with tempfile.TemporaryDirectory() as directory:
            store = self._create_store(directory, collection_name)
            reopened = None
            store_closed = False
            try:
                self.assertEqual(store.index_chunks(chunks, vectors), len(chunks))
                scoped_hits = store.search_documents(
                    vector, 10, "test-user", ["test-document"]
                )
                self.assertEqual(
                    [hit["chunk_id"] for hit in scoped_hits],
                    ["docker:selected:c0"],
                )
                self.assertEqual(scoped_hits[0]["document_id"], "test-document")
                self.assertEqual(scoped_hits[0]["user_id"], "test-user")
                self.assertEqual(
                    store.search_documents(
                        vector, 10, "unknown-user", ["test-document"]
                    ),
                    [],
                )
                foreign_user_hits = store.search_documents(
                    vector, 10, "other-user", ["test-document"]
                )
                self.assertEqual(
                    [hit["chunk_id"] for hit in foreign_user_hits],
                    ["docker:other-user:c0"],
                )
                other_document_hits = store.search_documents(
                    vector, 10, "test-user", ["other-document"]
                )
                self.assertEqual(
                    [hit["chunk_id"] for hit in other_document_hits],
                    ["docker:other-document:c0"],
                )
                store.close()
                store_closed = True

                reopened = self._create_store(directory, collection_name)
                self.assertEqual(
                    reopened.search_documents(
                        vector, 1, "test-user", ["test-document"]
                    )[0]["source"],
                    "selected.txt",
                )
                with self.assertRaisesRegex(ValueError, "incompatible with model"):
                    self._create_store(directory, collection_name, vector_dimension=5)
            finally:
                try:
                    self._cleanup_collection(collection_name)
                    client = QdrantClient(url=DOCKER_URL)
                    try:
                        self.assertFalse(client.collection_exists(collection_name))
                    finally:
                        client.close()
                finally:
                    try:
                        if reopened is not None:
                            reopened.close()
                    finally:
                        if not store_closed:
                            store.close()

    @staticmethod
    def _cleanup_collection(collection_name: str) -> None:
        client = QdrantClient(url=DOCKER_URL)
        try:
            if client.collection_exists(collection_name):
                client.delete_collection(collection_name)
        finally:
            client.close()

    @staticmethod
    def _create_store(
        directory: str,
        collection_name: str,
        vector_dimension: int = 4,
    ) -> PersistentVectorStore:
        return PersistentVectorStore(
            storage_path="unused-by-docker",
            metadata_path=Path(directory),
            collection_name=collection_name,
            model_name="docker-test-model",
            vector_dimension=vector_dimension,
            backend="docker",
            url=DOCKER_URL,
        )
