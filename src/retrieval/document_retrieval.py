"""Scoped document retrieval independent of chat and context assembly."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from src.embeddings.embedder import Embedder, MODEL_DIMENSIONS
from src.vectordb.vector_store import PersistentVectorStore


@dataclass(frozen=True)
class RetrievalRequest:
    query: str
    user_id: str
    document_ids: tuple[str, ...]
    top_k: int

    def __post_init__(self) -> None:
        if (
            not self.user_id
            or not self.document_ids
            or any(not item for item in self.document_ids)
        ):
            raise ValueError("Scoped retrieval requires a user and selected documents")


class DocumentRetriever(Protocol):
    """Return original scored hits and ordered chunks within the same owner scope."""

    def search(self, request: RetrievalRequest) -> list[dict[str, Any]]: ...

    def list_chunks(
        self, user_id: str, document_ids: Sequence[str], limit: int
    ) -> list[dict[str, Any]]: ...


class DenseDocumentRetriever:
    """Use the existing MiniLM embedder and scoped Qdrant Local methods."""

    def __init__(
        self,
        config: Mapping[str, Mapping[str, Any]],
        embedder_factory: Callable[[str], Embedder] = Embedder,
        vector_store_factory: Callable[..., PersistentVectorStore] = (
            PersistentVectorStore
        ),
    ) -> None:
        self.config = config
        self.embedder_factory = embedder_factory
        self.vector_store_factory = vector_store_factory

    def search(self, request: RetrievalRequest) -> list[dict[str, Any]]:
        embedder = self.embedder_factory(str(self.config["models"]["embedding"]))
        store = self._create_store(embedder.expected_dimension)
        try:
            vector = embedder.embed_query(request.query)
            return store.search_documents(
                vector, request.top_k, request.user_id, request.document_ids
            )
        finally:
            store.close()

    def list_chunks(
        self, user_id: str, document_ids: Sequence[str], limit: int
    ) -> list[dict[str, Any]]:
        if not user_id or not document_ids or any(not item for item in document_ids):
            raise ValueError("Scoped retrieval requires a user and selected documents")
        model_name = str(self.config["models"]["embedding"])
        store = self._create_store(MODEL_DIMENSIONS[model_name])
        try:
            return store.list_document_chunks(user_id, document_ids, limit)
        finally:
            store.close()

    def _create_store(self, dimension: int) -> PersistentVectorStore:
        application = self.config["application"]
        return self.vector_store_factory(
            storage_path=application["vector_storage_path"],
            metadata_path=application["vector_storage_path"],
            collection_name=application["vector_collection_name"],
            model_name=self.config["models"]["embedding"],
            vector_dimension=dimension,
            backend="local",
        )
