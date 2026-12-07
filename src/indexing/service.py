"""Index stored documents through ingestion, chunking, and embedding components."""
from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.chunking.chunker import Chunk, chunk_documents
from src.config import load_config
from src.embeddings.embedder import Embedder, MODEL_DIMENSIONS
from src.ingestion.loader import load_document_file
from src.retrieval.bm25 import BM25Index
from src.storage.document_service import DocumentStorageService, create_document_storage
from src.storage.models import DocumentRecord, DocumentStatus
from src.vectordb.vector_store import PersistentVectorStore


@dataclass(frozen=True)
class IndexResult:
    """Outcome of one document indexing request."""

    document: DocumentRecord
    reused: bool


class DocumentIndexService:
    """Coordinate one document index lifecycle without changing RAG Core defaults."""

    def __init__(
        self,
        config: Mapping[str, Mapping[str, Any]],
        storage_service: DocumentStorageService,
        embedder_factory: Callable[[str], Embedder] = Embedder,
        vector_store_factory: Callable[..., PersistentVectorStore] = (
            PersistentVectorStore
        ),
    ) -> None:
        self.config = config
        self.storage_service = storage_service
        self.embedder_factory = embedder_factory
        self.vector_store_factory = vector_store_factory
        self.lexical_index = BM25Index(config["application"]["storage_path"])

    def index_document(self, document_id: str, owner_id: str) -> IndexResult:
        """Index an owned document or reuse its completed index without embeddings."""
        document = self._get_owned_document(document_id, owner_id)
        if document.status == DocumentStatus.INDEXED:
            return IndexResult(document, True)
        if not self.storage_service.repository.mark_indexing(document_id, owner_id):
            raise ValueError("Document cannot be indexed")
        vector_store: PersistentVectorStore | None = None
        try:
            chunks = self._build_application_chunks(document)
            if not chunks:
                raise ValueError("Document has no usable text")
            embedder = self.embedder_factory(self.config["models"]["embedding"])
            vector_store = self._create_vector_store(embedder.expected_dimension)
            vector_store.delete_document(document.id, owner_id)
            self._index_chunk_batches(vector_store, embedder, chunks)
            self.lexical_index.replace_document(
                owner_id, document.id, document.sha256, chunks
            )
            if not self.storage_service.repository.mark_indexed(
                document.id, owner_id, len(chunks)
            ):
                vector_store.delete_document(document.id, owner_id)
                raise RuntimeError("Document indexing state could not be saved")
            indexed_document = self._get_owned_document(document.id, owner_id)
            return IndexResult(indexed_document, False)
        except Exception:
            if vector_store is not None:
                self._cleanup_partial_vectors(vector_store, document.id, owner_id)
            self.lexical_index.delete_document(owner_id, document.id)
            self.storage_service.repository.mark_index_failed(document.id, owner_id)
            raise
        finally:
            if vector_store is not None:
                vector_store.close()

    def delete_document(self, document_id: str, owner_id: str) -> bool:
        """Delete owned vectors, then soft-delete metadata and retain the original."""
        document = self._get_owned_document(document_id, owner_id)
        if document.status in {
            DocumentStatus.INDEXING,
            DocumentStatus.INDEXED,
            DocumentStatus.FAILED,
        }:
            vector_store = self._create_vector_store_for_document()
            try:
                vector_store.delete_document(document.id, owner_id)
            finally:
                vector_store.close()
        self.lexical_index.delete_document(owner_id, document.id)
        return self.storage_service.soft_delete_document(document.id, owner_id)

    def _get_owned_document(self, document_id: str, owner_id: str) -> DocumentRecord:
        document = self.storage_service.get_document(document_id, owner_id)
        if document is None or document.status == DocumentStatus.DELETED:
            raise LookupError("Document was not found")
        return document

    def _build_application_chunks(self, document: DocumentRecord) -> list[Chunk]:
        document_path = self.storage_service.file_storage.resolve_stored_path(
            document.stored_filename
        )
        records = load_document_file(document_path)
        named_records = [
            (document.original_filename, page, text) for _, page, text in records
        ]
        chunk_config = self.config["chunking"]
        strategy = str(chunk_config["strategy"])
        if document.original_filename.lower().endswith(".md"):
            strategy = "structure_aware"
        chunks = chunk_documents(
            named_records,
            chunk_size=int(chunk_config["chunk_size"]),
            chunk_overlap=int(chunk_config["chunk_overlap"]),
            strategy=strategy,
        )
        return [
            Chunk(
                text=chunk.text,
                source=document.original_filename,
                page=chunk.page,
                chunk_id=f"{document.id}:c{index}",
                section=chunk.section,
                split_reason=chunk.split_reason,
                user_id=document.owner_id,
                document_id=document.id,
                filename=document.original_filename,
                chunk_index=index,
            )
            for index, chunk in enumerate(chunks)
        ]

    def _create_vector_store_for_document(self) -> PersistentVectorStore:
        model_name = str(self.config["models"]["embedding"])
        return self._create_vector_store(MODEL_DIMENSIONS[model_name])

    def _index_chunk_batches(
        self,
        vector_store: PersistentVectorStore,
        embedder: Embedder,
        chunks: list[Chunk],
    ) -> None:
        batch_size = int(self.config["application"]["embedding_batch_size"])
        for chunk_batch in _batches(chunks, batch_size):
            vectors = embedder.embed_texts([chunk.text for chunk in chunk_batch])
            vector_store.index_chunks(chunk_batch, vectors)

    def _create_vector_store(self, vector_dimension: int) -> PersistentVectorStore:
        application = self.config["application"]
        return self.vector_store_factory(
            storage_path=application["vector_storage_path"],
            metadata_path=application["vector_storage_path"],
            collection_name=application["vector_collection_name"],
            model_name=self.config["models"]["embedding"],
            vector_dimension=vector_dimension,
            backend="local",
        )

    @staticmethod
    def _cleanup_partial_vectors(
        vector_store: PersistentVectorStore,
        document_id: str,
        owner_id: str,
    ) -> None:
        try:
            vector_store.delete_document(document_id, owner_id)
        except Exception:
            pass


def create_document_index_service(
    config: Mapping[str, Mapping[str, Any]] | None = None,
    storage_service: DocumentStorageService | None = None,
) -> DocumentIndexService:
    """Build indexing services without loading a model or opening Qdrant yet."""
    resolved_config = config if config is not None else load_config()
    return DocumentIndexService(
        resolved_config,
        storage_service or create_document_storage(resolved_config),
    )


def _batches(items: list[Chunk], batch_size: int) -> Iterator[list[Chunk]]:
    for start in range(0, len(items), batch_size):
        yield items[start : start + batch_size]
