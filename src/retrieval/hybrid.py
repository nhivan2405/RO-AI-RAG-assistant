"""Fuse scoped Dense and BM25 rankings without changing source evidence."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from src.retrieval.bm25 import BM25DocumentRetriever, BM25Index
from src.retrieval.document_retrieval import DenseDocumentRetriever, RetrievalRequest
from src.storage.document_service import DocumentStorageService
from src.storage.models import DocumentStatus


def reciprocal_rank_fusion(
    dense: Sequence[dict[str, Any]],
    lexical: Sequence[dict[str, Any]],
    top_k: int,
    rank_constant: int = 60,
) -> list[dict[str, Any]]:
    """Return unique original payloads with normalized RRF relevance scores."""
    if rank_constant <= 0 or top_k <= 0:
        raise ValueError("RRF parameters must be positive")
    by_id: dict[str, dict[str, Any]] = {}
    scores: dict[str, float] = {}
    ranks: dict[str, dict[str, int]] = {}
    for name, hits in (("dense", dense), ("bm25", lexical)):
        for position, hit in enumerate(hits, start=1):
            chunk_id = str(hit["chunk_id"])
            if name in ranks.get(chunk_id, {}):
                continue
            ranks.setdefault(chunk_id, {})[name] = position
            scores[chunk_id] = (
                scores.get(chunk_id, 0.0)
                + 1 / (rank_constant + position)
            )
            # Ưu tiên payload Dense khi cùng chunk để giữ metadata citation hiện hữu.
            if chunk_id not in by_id or name == "dense":
                by_id[chunk_id] = hit
    ordered = sorted(scores, key=lambda key: (-scores[key], key))[:top_k]
    maximum = 2 / (rank_constant + 1)
    dense_scores = {str(hit["chunk_id"]): hit["score"] for hit in dense}
    return [
        {
            **by_id[key],
            "score": scores[key] / maximum,
            "dense_score": dense_scores.get(key),
            "retrieval_ranks": ranks[key],
        }
        for key in ordered
    ]


class HybridDocumentRetriever:
    """Fall back to Dense when selected documents lack a complete lexical index."""

    def __init__(
        self,
        dense: DenseDocumentRetriever,
        lexical: BM25DocumentRetriever,
        index: BM25Index,
        storage: DocumentStorageService,
        rank_constant: int,
    ) -> None:
        self.dense, self.lexical, self.index = dense, lexical, index
        self.storage, self.rank_constant = storage, rank_constant

    def search(self, request: RetrievalRequest) -> list[dict[str, Any]]:
        documents = {}
        for document_id in request.document_ids:
            document = self.storage.get_document(document_id, request.user_id)
            if document is None or document.status != DocumentStatus.INDEXED:
                raise LookupError("Selected document was not found or is not indexed")
            documents[document_id] = (document.sha256, document.index_chunk_count)
        dense_hits = self.dense.search(request)
        lexical_ids = tuple(
            document_id
            for document_id, metadata in documents.items()
            if self.index.complete(request.user_id, {document_id: metadata})
        )
        if not lexical_ids:
            return dense_hits
        # Chỉ dùng BM25 cho snapshot hợp lệ; Dense vẫn bao phủ mọi tài liệu đã chọn.
        lexical_request = RetrievalRequest(
            request.query, request.user_id, lexical_ids, request.top_k
        )
        lexical_hits = self.lexical.search(lexical_request)
        return reciprocal_rank_fusion(
            dense_hits,
            lexical_hits,
            request.top_k,
            self.rank_constant,
        )

    def list_chunks(
        self,
        user_id: str,
        document_ids: Sequence[str],
        limit: int,
    ) -> list[dict[str, Any]]:
        return self.dense.list_chunks(user_id, document_ids, limit)
