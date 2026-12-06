import unittest
from copy import deepcopy
from tempfile import TemporaryDirectory

from src.chat.learning import prepare_evidence, resolve_learning_plan, scoped_history
from src.chat.repository import ConversationRepository
from src.chat.service import ChatService
from src.config import load_config
from src.retrieval.advanced import AdvancedDocumentRetriever, query_parts, query_terms
from src.retrieval.document_retrieval import RetrievalRequest
from src.storage.database import StorageDatabase
from src.storage.document_service import create_document_storage


class ScopedRetriever:
    def __init__(self, hits):
        self.hits = hits
        self.requests = []

    def search(self, request):
        self.requests.append(request)
        return list(self.hits.get(request.query, []))

    def list_chunks(self, user_id, document_ids, limit):
        return []


def hit(chunk, text, dense=None, ranks=None, document="d"):
    result = {"chunk_id": chunk, "document_id": document, "text": text,
              "score": 0.99 if ranks else 0.6, "page": 2, "section": "Rules"}
    if ranks:
        result.update(retrieval_ranks=ranks, dense_score=dense)
    return result


class AdvancedRetrievalTest(unittest.TestCase):
    def test_terms_keep_entities_numbers_and_negation(self):
        self.assertTrue({"bge-m3", "3.8", "không"} <= query_terms("BGE-M3 GPA 3.8 không hợp lệ"))
        self.assertEqual(query_parts("Điều kiện gì? Mức phí bao nhiêu?", 2),
                         ("Điều kiện gì", "Mức phí bao nhiêu"))

    def test_multi_hop_scope_deduplication_and_evidence(self):
        question = "Điều kiện gì? Mức phí bao nhiêu?"
        base = ScopedRetriever({
            question: [hit("a", "Điều kiện GPA 3.8", 0.7, {"dense": 1}, "d1")],
            "Mức phí bao nhiêu": [hit("b", "Mức phí 200000", None, {"bm25": 1}, "d2"),
                                   hit("a", "Điều kiện GPA 3.8", 0.7, {"dense": 2}, "d1")],
        })
        result = AdvancedDocumentRetriever(base, 2).search(
            RetrievalRequest(question, "owner", ("d1", "d2"), 5))
        self.assertEqual({item["chunk_id"] for item in result}, {"a", "b"})
        self.assertTrue(all(item.user_id == "owner" and item.document_ids == ("d1", "d2")
                            for item in base.requests))
        self.assertEqual(len(base.requests), 2)
        self.assertEqual(result[0]["page"], 2)

    def test_rrf_not_confidence_and_irrelevant_rejected(self):
        question = "NET-RAG-103-2026"
        base = ScopedRetriever({question: [hit("irrelevant", "Unrelated content", 0.1, {"dense": 1, "bm25": 1}),
                                          hit("relevant", "NET-RAG-103-2026", None, {"bm25": 2})]})
        config = deepcopy(load_config())
        result = AdvancedDocumentRetriever(base, 0).search(RetrievalRequest(question, "owner", ("d",), 5))
        context, kept = prepare_evidence("qa", result, config)
        self.assertEqual([item["chunk_id"] for item in kept], ["relevant"])
        self.assertEqual(context.citations[0].metadata["chunk_id"], "relevant")
        self.assertEqual(result[0]["retrieval_score"], 0.99)

    def test_legacy_dense_exact_parity_and_invalid_scope(self):
        original = [hit("a", "Some text")]
        base = ScopedRetriever({"question": original})
        result = AdvancedDocumentRetriever(base, 2).search(RetrievalRequest("question", "owner", ("d",), 5))
        self.assertEqual(result, original)
        self.assertEqual(len(base.requests), 1)
        with self.assertRaises(ValueError):
            RetrievalRequest("question", "owner", (), 5)

    def test_follow_up_uses_only_selected_cited_history(self):
        class Message:
            def __init__(self, content, document):
                self.content = content
                self.citations = [{"document_id": document, "excerpt": content}]

        history = [Message("Stale GPA 2.0", "other"), Message("Current GPA 3.8", "selected")]
        selected = scoped_history(history, {"selected"})
        plan = resolve_learning_plan("Còn điều kiện nào?", None, selected)
        self.assertIn("3.8", plan.query)
        self.assertNotIn("2.0", plan.query)
        self.assertEqual(scoped_history(history, {"missing"}), [])

    def test_configured_hybrid_composition_and_dense_compatibility(self):
        with TemporaryDirectory() as directory:
            config = deepcopy(load_config())
            config["application"]["storage_path"] = directory
            storage = create_document_storage(config)
            repository = ConversationRepository(StorageDatabase(directory))
            service = ChatService(config, storage, repository)
            self.assertIsInstance(service.document_retriever, AdvancedDocumentRetriever)
            config["retrieval"]["strategy"] = "dense"
            dense_service = ChatService(config, storage, repository)
            self.assertNotIsInstance(dense_service.document_retriever, AdvancedDocumentRetriever)


if __name__ == "__main__":
    unittest.main()
