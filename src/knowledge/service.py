"""Lazy index and retrieval for the verified Rô AI user guide."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from qdrant_client import models

from src.chunking.chunker import Chunk, chunk_documents
from src.config import load_config
from src.embeddings.embedder import Embedder
from src.vectordb.vector_store import PersistentVectorStore


GUIDE_SOURCE = "ro_ai_user_guide.md"
GUIDE_DOCUMENT_ID = "system:ro_ai_user_guide"
COLLECTION_NAME = "rag_system_knowledge_v1"
ONBOARDING_SUGGESTIONS = (
    "Tôi bắt đầu sử dụng Rô AI như thế nào?",
    "Rô AI hỗ trợ định dạng tài liệu nào?",
    "Làm sao để xem citation?",
)


class KnowledgeService:
    def __init__(self, config: Mapping[str, Mapping[str, Any]]) -> None:
        self.config = config

    def search(self, question: str) -> list[dict[str, Any]]:
        """Retrieve only built-in guide evidence from its dedicated collection."""
        embedder = Embedder(str(self.config["models"]["embedding"]))
        store = self._store(embedder.expected_dimension)
        try:
            self._ensure_index(store, embedder)
            return store.search(
                embedder.embed_query(question),
                int(self.config["retrieval"]["top_k"]),
            )
        finally:
            store.close()

    def _ensure_index(self, store: PersistentVectorStore, embedder: Embedder) -> None:
        content = _guide_path().read_text(encoding="utf-8")
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        manifest_path = _manifest_path(self.config)
        if _read_hash(manifest_path) == content_hash:
            return
        self._remove_previous_guide(store)
        chunks = _guide_chunks(content, self.config)
        vectors = embedder.embed_texts([chunk.text for chunk in chunks])
        store.index_chunks(chunks, vectors)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps({"sha256": content_hash}), encoding="utf-8")

    def _remove_previous_guide(self, store: PersistentVectorStore) -> None:
        store.client.delete(
            collection_name=store.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="document_id",
                            match=models.MatchValue(value=GUIDE_DOCUMENT_ID),
                        )
                    ]
                )
            ),
        )

    def _store(self, dimension: int) -> PersistentVectorStore:
        path = self.config["application"]["vector_storage_path"]
        return PersistentVectorStore(
            path,
            COLLECTION_NAME,
            self.config["models"]["embedding"],
            dimension,
            metadata_path=path,
        )


def _guide_chunks(content: str, config: Mapping[str, Mapping[str, Any]]) -> list[Chunk]:
    chunking = config["chunking"]
    chunks = chunk_documents(
        [(GUIDE_SOURCE, None, content)],
        int(chunking["chunk_size"]),
        int(chunking["chunk_overlap"]),
        str(chunking["strategy"]),
    )
    return [
        Chunk(
            chunk.text,
            GUIDE_SOURCE,
            chunk.page,
            f"{GUIDE_DOCUMENT_ID}:c{index}",
            chunk.section,
            chunk.split_reason,
            document_id=GUIDE_DOCUMENT_ID,
            filename=GUIDE_SOURCE,
            chunk_index=index,
        )
        for index, chunk in enumerate(chunks)
    ]


def _guide_path() -> Path:
    return Path(__file__).resolve().parents[2] / "knowledge_base" / GUIDE_SOURCE


def _manifest_path(config: Mapping[str, Mapping[str, Any]]) -> Path:
    return Path(config["application"]["vector_storage_path"]) / ".system_knowledge_hash.json"


def _read_hash(path: Path) -> str | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get("sha256")
