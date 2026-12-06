import unittest
from copy import deepcopy
from tempfile import TemporaryDirectory

from src.chat.repository import ConversationRepository
from src.chat.service import ChatService
from src.config import load_config
from src.retrieval.document_retrieval import DenseDocumentRetriever, RetrievalRequest
from src.storage.database import StorageDatabase
from src.storage.document_service import create_document_storage


class FakeEmbedder:
    expected_dimension = 384

    def __init__(self, model_name):
        self.model_name = model_name

    def embed_query(self, query):
        return [1.0] + [0.0] * 383


class RecordingStore:
    instances = []
    hits = []

    def __init__(self, **kwargs):
        self.config = kwargs
        self.calls = []
        self.closed = False
        self.instances.append(self)

    def search_documents(self, vector, top_k, user_id, document_ids):
        self.calls.append((vector, top_k, user_id, tuple(document_ids)))
        return self.hits

    def list_document_chunks(self, user_id, document_ids, limit):
        self.calls.append((user_id, tuple(document_ids), limit))
        return self.hits

    def close(self):
        self.closed = True


class DenseDocumentRetrieverTest(unittest.TestCase):
    def setUp(self):
        self.config = deepcopy(load_config())
        RecordingStore.instances = []
        RecordingStore.hits = []
        self.retriever = DenseDocumentRetriever(self.config, FakeEmbedder, RecordingStore)

    def test_scoped_request_and_metadata_ranking_parity(self):
        hits = [
            {"score": 0.9, "chunk_id": "b", "page": 2, "section": "B", "document_id": "d2"},
            {"score": 0.8, "chunk_id": "a", "page": 1, "section": "A", "document_id": "d1"},
        ]
        RecordingStore.hits = hits
        request = RetrievalRequest("question", "owner", ("d1", "d2"), 5)

        result = self.retriever.search(request)

        store = RecordingStore.instances[-1]
        self.assertIs(result, hits)
        self.assertEqual([hit["chunk_id"] for hit in result], ["b", "a"])
        self.assertEqual(store.calls, [([1.0] + [0.0] * 383, 5, "owner", ("d1", "d2"))])
        self.assertEqual(store.config["vector_dimension"], 384)
        self.assertEqual(store.config["collection_name"], self.config["application"]["vector_collection_name"])
        self.assertTrue(store.closed)

    def test_empty_and_low_score_hits_are_not_modified(self):
        for hits in ([], [{"score": 0.1, "chunk_id": "low"}]):
            RecordingStore.hits = hits
            self.assertIs(self.retriever.search(RetrievalRequest("q", "u", ("d",), 5)), hits)

    def test_chunk_listing_preserves_scope_order_and_limit(self):
        RecordingStore.hits = [{"document_id": "d", "chunk_id": "c", "page": 3}]
        self.assertIs(self.retriever.list_chunks("u", ["d"], 40), RecordingStore.hits)
        self.assertEqual(RecordingStore.instances[-1].calls, [("u", ("d",), 40)])
        self.assertTrue(RecordingStore.instances[-1].closed)

    def test_missing_scope_rejected_before_opening_store(self):
        for user, documents in (("", ("d",)), ("u", ()), ("u", ("",))):
            with self.assertRaises(ValueError):
                self.retriever.search(RetrievalRequest("q", user, documents, 5))
            with self.assertRaises(ValueError):
                self.retriever.list_chunks(user, documents, 40)
        self.assertEqual(RecordingStore.instances, [])

    def test_store_closed_when_embedding_raises(self):
        class BrokenEmbedder(FakeEmbedder):
            def embed_query(self, query):
                raise RuntimeError("embedding failure")

        retriever = DenseDocumentRetriever(self.config, BrokenEmbedder, RecordingStore)
        with self.assertRaises(RuntimeError):
            retriever.search(RetrievalRequest("q", "u", ("d",), 5))
        self.assertTrue(RecordingStore.instances[-1].closed)

    def test_chat_rejects_unowned_document_before_injected_retrieval(self):
        class SpyRetriever:
            calls = 0

            def search(self, request):
                self.calls += 1
                return []

            def list_chunks(self, user_id, document_ids, limit):
                self.calls += 1
                return []

        with TemporaryDirectory() as directory:
            config = deepcopy(self.config)
            config["application"]["storage_path"] = directory
            storage = create_document_storage(config)
            repository = ConversationRepository(StorageDatabase(directory))
            spy = SpyRetriever()
            service = ChatService(config, storage, repository, document_retriever=spy)
            with self.assertRaises(LookupError):
                service.ask("user", "Question", ["unowned-document"])
            self.assertEqual(spy.calls, 0)


if __name__ == "__main__":
    unittest.main()
