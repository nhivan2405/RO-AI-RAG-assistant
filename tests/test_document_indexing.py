from copy import deepcopy
from io import BytesIO
import tempfile
import unittest

from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from qdrant_client import models

from src.auth.service import create_authentication_service
from src.config import load_config
from src.indexing.service import DocumentIndexService
from src.retrieval.bm25 import BM25Index
from src.storage.document_service import create_document_storage
from src.vectordb.vector_store import PersistentVectorStore


# Kiểm tra indexing dùng Qdrant Local cô lập mà không tải model thật.
class FakeEmbedder:
    calls = 0

    def __init__(self, model_name: str) -> None:
        self.expected_dimension = 384

    def embed_texts(self, texts):
        type(self).calls += 1
        return [[1.0] + [0.0] * 383 for _ in texts]


class FailingVectorStore:
    delete_calls = 0

    def __init__(self, **kwargs) -> None:
        pass

    def delete_document(self, document_id: str, user_id: str) -> None:
        type(self).delete_calls += 1

    def index_chunks(self, chunks, vectors) -> None:
        raise RuntimeError("Simulated partial vector write")

    def close(self) -> None:
        pass


class DocumentIndexingTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.config = deepcopy(load_config())
        self.config["application"]["storage_path"] = self.directory.name
        self.config["application"]["vector_storage_path"] = f"{self.directory.name}/vectors"
        self.auth_service = create_authentication_service(self.config)
        self.user = self.auth_service.register("student@example.com", "secure-pass-123")
        self.storage_service = create_document_storage(self.config)
        self.index_service = DocumentIndexService(
            self.config,
            self.storage_service,
            embedder_factory=FakeEmbedder,
        )
        FakeEmbedder.calls = 0

    def tearDown(self):
        self.directory.cleanup()

    def test_indexes_payload_reuses_completed_index_and_cleans_vectors(self):
        document = self.storage_service.store_document(
            "guide.txt",
            b"Quy dinh thu nhat.\n\nQuy dinh thu hai.",
            owner_id=self.user.id,
        )

        result = self.index_service.index_document(document.id, self.user.id)
        repeated_result = self.index_service.index_document(document.id, self.user.id)
        restarted_service = DocumentIndexService(
            self.config,
            create_document_storage(self.config),
            embedder_factory=FakeEmbedder,
        )
        restarted_result = restarted_service.index_document(document.id, self.user.id)
        payloads = self._document_payloads(document.id)

        self.assertFalse(result.reused)
        self.assertEqual(result.document.status.value, "indexed")
        self.assertGreater(result.document.index_chunk_count, 0)
        self.assertTrue(repeated_result.reused)
        self.assertTrue(restarted_result.reused)
        self.assertEqual(FakeEmbedder.calls, 1)
        self.assertTrue(payloads)
        self.assertEqual(payloads[0]["user_id"], self.user.id)
        self.assertEqual(payloads[0]["document_id"], document.id)
        self.assertEqual(payloads[0]["filename"], "guide.txt")
        self.assertIn("chunk_index", payloads[0])
        self.assertIn("text", payloads[0])
        lexical = BM25Index(self.directory.name)
        self.assertTrue(lexical.complete(self.user.id, {document.id: (document.sha256, result.document.index_chunk_count)}))

        self.assertTrue(self.index_service.delete_document(document.id, self.user.id))
        self.assertEqual(self._document_payloads(document.id), [])
        self.assertFalse(lexical.complete(self.user.id, {document.id: (document.sha256, result.document.index_chunk_count)}))
        self.assertEqual(
            self.storage_service.get_document(document.id, self.user.id).status.value,
            "deleted",
        )

    def test_failed_index_can_retry_after_partial_vector_cleanup(self):
        document = self.storage_service.store_document(
            "retry.txt", b"Noi dung retry.", owner_id=self.user.id
        )
        self.storage_service.repository.mark_index_failed(document.id, self.user.id)

        result = self.index_service.index_document(document.id, self.user.id)

        self.assertEqual(result.document.status.value, "indexed")
        self.assertTrue(self._document_payloads(document.id))

    def test_marks_document_failed_and_cleans_vectors_after_index_error(self):
        document = self.storage_service.store_document(
            "failure.txt", b"Noi dung gay loi.", owner_id=self.user.id
        )
        FailingVectorStore.delete_calls = 0
        failing_service = DocumentIndexService(
            self.config,
            self.storage_service,
            embedder_factory=FakeEmbedder,
            vector_store_factory=FailingVectorStore,
        )

        with self.assertRaisesRegex(RuntimeError, "Simulated partial vector write"):
            failing_service.index_document(document.id, self.user.id)

        failed_document = self.storage_service.get_document(document.id, self.user.id)
        self.assertEqual(failed_document.status.value, "failed")
        self.assertEqual(FailingVectorStore.delete_calls, 2)

    def test_defers_embedding_until_index_is_requested(self):
        document = self.storage_service.store_document(
            "deferred.txt", b"No embedding yet.", owner_id=self.user.id
        )

        self.assertEqual(FakeEmbedder.calls, 0)
        self.assertEqual(document.status.value, "stored")

    def test_indexes_large_document_in_configured_embedding_batches(self):
        self.config["application"]["embedding_batch_size"] = 2
        document = self.storage_service.store_document(
            "large.txt", ("Noi dung hoc tap. " * 500).encode(), owner_id=self.user.id
        )

        result = self.index_service.index_document(document.id, self.user.id)

        self.assertGreater(result.document.index_chunk_count, 2)
        self.assertGreater(FakeEmbedder.calls, 1)
        self.assertEqual(len(self._document_payloads(document.id)), result.document.index_chunk_count)

    def test_indexes_extractable_pdf_and_docx(self):
        for filename, content in {
            "guide.pdf": self._pdf_content("PDF extractable content"),
            "guide.docx": self._docx_content("DOCX extractable content"),
        }.items():
            with self.subTest(filename=filename):
                document = self.storage_service.store_document(
                    filename, content, owner_id=self.user.id
                )
                result = self.index_service.index_document(document.id, self.user.id)

                self.assertEqual(result.document.status.value, "indexed")
                self.assertGreater(result.document.index_chunk_count, 0)

    def test_indexes_markdown_and_preserves_heading_section(self):
        document = self.storage_service.store_document(
            "study.md",
            "# Đại số tuyến tính\n\n## Ma trận\n\nNội dung về ma trận.".encode("utf-8"),
            owner_id=self.user.id,
        )
        result = self.index_service.index_document(document.id, self.user.id)
        payloads = self._document_payloads(document.id)
        self.assertEqual(result.document.status.value, "indexed")
        self.assertTrue(any("Ma trận" in str(payload.get("section")) for payload in payloads))

    @staticmethod
    def _docx_content(text: str) -> bytes:
        document = Document()
        document.add_paragraph(text)
        output = BytesIO()
        document.save(output)
        return output.getvalue()

    @staticmethod
    def _pdf_content(text: str) -> bytes:
        writer = PdfWriter()
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        font_reference = writer._add_object(font)
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): font_reference,
            }),
        })
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
        output = BytesIO()
        writer.write(output)
        return output.getvalue()

    def _document_payloads(self, document_id: str) -> list[dict]:
        store = PersistentVectorStore(
            storage_path=self.config["application"]["vector_storage_path"],
            metadata_path=self.config["application"]["vector_storage_path"],
            collection_name=self.config["application"]["vector_collection_name"],
            model_name=self.config["models"]["embedding"],
            vector_dimension=384,
        )
        try:
            result = store.client.scroll(
                collection_name=store.collection_name,
                scroll_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="document_id", match=models.MatchValue(value=document_id)
                        )
                    ]
                ),
                limit=100,
                with_payload=True,
                with_vectors=False,
            )
            return [dict(point.payload or {}) for point in result[0]]
        finally:
            store.close()
