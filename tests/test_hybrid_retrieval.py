import tempfile
import unittest
from copy import deepcopy

from src.chunking.chunker import Chunk
from src.auth.service import create_authentication_service
from src.chat.repository import ConversationRepository
from src.chat.service import ChatService, GENERATION_FAILURE_MESSAGE
from src.config import load_config
from src.indexing.service import DocumentIndexService
from src.retrieval.bm25 import BM25DocumentRetriever, BM25Index, tokenize
from src.retrieval.document_retrieval import RetrievalRequest
from src.retrieval.hybrid import HybridDocumentRetriever, reciprocal_rank_fusion
from src.retrieval.advanced import AdvancedDocumentRetriever
from src.retrieval.retriever import FALLBACK_MESSAGE
from src.storage.models import DocumentStatus
from src.storage.database import StorageDatabase
from src.storage.document_service import create_document_storage
from tests.test_task06_integration import FixedEmbedder


def chunk(user, document, name, text):
    return Chunk(text, name, 2, f"{document}:c0", section="Rules", user_id=user,
                 document_id=document, filename=name, chunk_index=0)


class BM25Test(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.index = BM25Index(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_tokenization_and_keyword_matching(self):
        tokens = tokenize("Học phí GPA 3.8 C++ BGE-M3 2026/27 A.1")
        self.assertIn("học", tokens)
        self.assertIn("phí", tokens)
        self.assertIn("gpa", tokens)
        self.assertIn("3.8", tokens)
        self.assertIn("bge-m3", tokens)
        self.assertIn("2026/27", tokens)
        self.assertIn("a.1", tokens)
        self.assertIn("c++", tokens)
        self.assertIn("50%", tokenize("50% tuition"))
        self.assertIn("x^2", tokenize("x^2 + 1"))
        self.index.replace_document("u", "d", "hash", [chunk("u", "d", "guide.txt", "Học phí GPA 3.8 BGE-M3 2026/27")])
        hits = self.index.search(RetrievalRequest("BGE-M3 học phí 3.8", "u", ("d",), 5))
        self.assertEqual([hit["chunk_id"] for hit in hits], ["d:c0"])
        self.assertEqual((hits[0]["page"], hits[0]["section"], hits[0]["filename"]), (2, "Rules", "guide.txt"))

    def test_restart_reuse_replace_delete_and_scope(self):
        self.index.replace_document("u", "d", "hash", [chunk("u", "d", "guide.txt", "first evidence")])
        reopened = BM25Index(self.directory.name)
        self.assertTrue(reopened.complete("u", {"d": ("hash", 1)}))
        self.assertFalse(reopened.complete("u", {"d": ("changed", 1)}))
        self.assertFalse(reopened.complete("other", {"d": ("hash", 1)}))
        self.assertEqual(reopened.search(RetrievalRequest("first", "other", ("d",), 5)), [])
        self.assertEqual(reopened.search(RetrievalRequest("first", "u", ("other",), 5)), [])
        reopened.replace_document("u", "d", "new-hash", [chunk("u", "d", "guide.txt", "second evidence")])
        self.assertFalse(reopened.complete("u", {"d": ("hash", 1)}))
        self.assertEqual(reopened.search(RetrievalRequest("first", "u", ("d",), 5)), [])
        self.assertEqual(len(reopened.search(RetrievalRequest("second", "u", ("d",), 5))), 1)
        reopened.delete_document("u", "d")
        self.assertFalse(reopened.complete("u", {"d": ("new-hash", 1)}))

    def test_invalid_scope_and_empty_query(self):
        with self.assertRaises(ValueError):
            self.index.replace_document("u", "d", "hash", [chunk("other", "d", "x", "text")])
        self.assertEqual(self.index.search(RetrievalRequest("", "u", ("d",), 5)), [])


class FusionTest(unittest.TestCase):
    def test_ranking_deduplication_and_metadata(self):
        dense = [{"chunk_id": "a", "score": 0.9, "document_id": "d", "page": 2, "text": "A"},
                 {"chunk_id": "b", "score": 0.8, "text": "B"}]
        lexical = [{"chunk_id": "b", "score": 4, "text": "B"}, {"chunk_id": "a", "score": 3, "text": "different"}]
        hits = reciprocal_rank_fusion(dense, lexical, 5)
        self.assertEqual([hit["chunk_id"] for hit in hits], ["a", "b"])
        self.assertEqual(hits[0]["text"], "A")
        self.assertEqual(hits[0]["page"], 2)
        self.assertEqual(hits[0]["retrieval_ranks"], {"dense": 1, "bm25": 2})
        self.assertAlmostEqual(hits[0]["score"], hits[1]["score"])
        self.assertEqual(reciprocal_rank_fusion([], [], 5), [])
        self.assertEqual(len(reciprocal_rank_fusion([], lexical, 5)), 2)

    def test_hybrid_falls_back_for_legacy_index(self):
        class Dense:
            def search(self, request):
                return [{"chunk_id": "dense", "score": 0.8}]

            def list_chunks(self, user_id, document_ids, limit):
                return []

        class Storage:
            def get_document(self, document_id, user_id):
                return type("Record", (), {"sha256": "hash", "index_chunk_count": 1,
                                            "status": DocumentStatus.INDEXED})() if user_id == "u" else None

        with tempfile.TemporaryDirectory() as directory:
            index = BM25Index(directory)
            retriever = HybridDocumentRetriever(Dense(), BM25DocumentRetriever(index), index, Storage(), 60)
            self.assertEqual(retriever.search(RetrievalRequest("q", "u", ("d",), 5))[0]["chunk_id"], "dense")
            with self.assertRaises(LookupError):
                retriever.search(RetrievalRequest("q", "other", ("d",), 5))

    def test_hybrid_handles_lexical_only_and_both_empty(self):
        class EmptyDense:
            def search(self, request):
                return []

            def list_chunks(self, user_id, document_ids, limit):
                return []

        class Storage:
            def get_document(self, document_id, user_id):
                return type("Record", (), {"sha256": "hash", "index_chunk_count": 1,
                                            "status": DocumentStatus.INDEXED})()

        with tempfile.TemporaryDirectory() as directory:
            index = BM25Index(directory)
            index.replace_document("u", "d", "hash", [chunk("u", "d", "guide.txt", "Aurora scholarship")])
            hybrid = HybridDocumentRetriever(EmptyDense(), BM25DocumentRetriever(index), index, Storage(), 60)
            hits = hybrid.search(RetrievalRequest("Aurora", "u", ("d",), 5))
            self.assertEqual([hit["chunk_id"] for hit in hits], ["d:c0"])
            self.assertEqual(hits[0]["retrieval_ranks"], {"bm25": 1})
            self.assertEqual(hybrid.search(RetrievalRequest("absent", "u", ("d",), 5)), [])


class HybridChatIntegrationTest(unittest.TestCase):
    def test_mixed_snapshots_keep_scoped_lexical_evidence_in_chat(self):
        class WeakDense:
            def search(self, request):
                return [{"chunk_id": f"{legacy.id}:c0", "score": 0.49,
                         "text": "Unrelated", "document_id": legacy.id,
                         "user_id": request.user_id}]

            def list_chunks(self, user_id, document_ids, limit):
                return []

        with tempfile.TemporaryDirectory() as directory:
            config = deepcopy(load_config())
            config["application"]["storage_path"] = directory
            config["retrieval"]["strategy"] = "hybrid"
            config["retrieval"]["advanced_enabled"] = True
            auth = create_authentication_service(config)
            user = auth.register("mixed@example.com", "secure-pass-123")
            other = auth.register("outsider@example.com", "secure-pass-123")
            storage = create_document_storage(config)
            legacy = storage.store_document("legacy.txt", b"Unrelated", owner_id=user.id)
            current = storage.store_document("network.txt", b"Document reference code", owner_id=user.id)
            storage.repository.mark_indexed(legacy.id, user.id, 1)
            storage.repository.mark_indexed(current.id, user.id, 1)
            index = BM25Index(directory)
            index.replace_document(user.id, current.id, current.sha256, [
                chunk(user.id, current.id, "network.txt", "Document reference code: NET-RAG-103-2026")
            ])
            hybrid = HybridDocumentRetriever(
                WeakDense(), BM25DocumentRetriever(index), index, storage, 60
            )
            retriever = AdvancedDocumentRetriever(hybrid, 2)
            chat = ChatService(config, storage, ConversationRepository(StorageDatabase(directory)),
                               answer_generator=lambda question, context: "NET-RAG-103-2026 [1]",
                               document_retriever=retriever)
            question = "Document reference code là gì?"
            result = chat.ask(user.id, question, [legacy.id, current.id])
            self.assertTrue(result.assistant_message.content.startswith("NET-RAG-103-2026 [1]"))
            self.assertEqual(result.assistant_message.citations[0]["document_id"], current.id)
            self.assertEqual(result.assistant_message.citations[0]["chunk_id"], f"{current.id}:c0")
            follow_up = chat.ask(user.id, question, [legacy.id, current.id], result.conversation.id)
            self.assertTrue(follow_up.assistant_message.content.startswith("NET-RAG-103-2026 [1]"))
            self.assertEqual(follow_up.assistant_message.citations[0]["document_id"], current.id)
            self.assertEqual(chat.ask(user.id, "Unrelated unknown?", [legacy.id, current.id]).assistant_message.content,
                             FALLBACK_MESSAGE)
            self.assertEqual(chat.ask(user.id, question, [legacy.id]).assistant_message.content,
                             FALLBACK_MESSAGE)
            with self.assertRaises(LookupError):
                chat.ask(other.id, question, [current.id])
            chat.answer_generator = lambda question, context: "NET-RAG-103-2027 [1]"
            self.assertEqual(chat.ask(user.id, question, [legacy.id, current.id]).assistant_message.content,
                             GENERATION_FAILURE_MESSAGE)

    def test_index_reuse_chat_citation_and_delete(self):
        with tempfile.TemporaryDirectory() as directory:
            config = deepcopy(load_config())
            config["application"]["storage_path"] = directory
            config["application"]["vector_storage_path"] = f"{directory}/vectors"
            config["retrieval"]["strategy"] = "hybrid"
            config["retrieval"]["min_score"] = 0.0
            auth = create_authentication_service(config)
            user = auth.register("hybrid@example.com", "secure-pass-123")
            other = auth.register("other-hybrid@example.com", "secure-pass-123")
            storage = create_document_storage(config)
            indexer = DocumentIndexService(config, storage, embedder_factory=FixedEmbedder)
            document, reused_upload = storage.store_or_reuse_document(
                "policy.txt", b"Aurora scholarship requires GPA 3.8 and conduct 90.", owner_id=user.id,
            )
            self.assertFalse(reused_upload)
            self.assertFalse(indexer.index_document(document.id, user.id).reused)
            self.assertTrue(indexer.index_document(document.id, user.id).reused)
            chat = ChatService(
                config, storage, ConversationRepository(StorageDatabase(directory)),
                embedder_factory=FixedEmbedder, answer_generator=lambda q, ctx: "Aurora [1]",
            )
            response = chat.ask(user.id, "Aurora scholarship GPA", [document.id])
            self.assertEqual(response.assistant_message.citations[0]["chunk_id"], f"{document.id}:c0")
            self.assertEqual(response.assistant_message.citations[0]["document_id"], document.id)
            with self.assertRaises(LookupError):
                chat.ask(other.id, "Aurora scholarship GPA", [document.id])
            self.assertTrue(indexer.delete_document(document.id, user.id))
            with self.assertRaises(LookupError):
                chat.ask(user.id, "Aurora scholarship GPA", [document.id])


if __name__ == "__main__":
    unittest.main()
