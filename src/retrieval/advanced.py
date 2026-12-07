"""Bounded, scoped retrieval expansion and evidence-aware ranking."""
from __future__ import annotations

from collections.abc import Sequence
import re
from typing import Any

from src.retrieval.bm25 import tokenize
from src.retrieval.document_retrieval import DocumentRetriever, RetrievalRequest


STOP_WORDS = {
    "a", "an", "and", "are", "can", "do", "does", "for", "in", "is", "of",
    "the", "to", "what", "when", "which", "who", "with", "bao", "bạn", "có",
    "cho", "của", "được", "gì", "hay", "khi", "là", "nào", "những", "theo",
    "trong", "từ", "và", "với", "ở", "đâu", "nhiêu", "mấy",
}


def query_terms(text: str) -> set[str]:
    """Retain distinctive words, numbers and technical identifiers."""
    return set(tokenize(text)) - STOP_WORDS


def query_parts(query: str, limit: int) -> tuple[str, ...]:
    """Split explicit clauses without rewriting entities or negation."""
    separator = r"[?;]+|\s+(?:và|and)\s+(?=(?:điều kiện|mức|what|when|how)\b)"
    parts = [
        item.strip()
        for item in re.split(separator, query, flags=re.IGNORECASE)
        if item.strip()
    ]
    return tuple(parts[:limit + 1]) if len(parts) > 1 else (query,)


def _coverage(terms: set[str], hit: dict[str, Any]) -> float:
    if not terms:
        return 0.0
    return len(terms & query_terms(str(hit.get("text", "")))) / len(terms)


def _rank(
    hits: Sequence[dict[str, Any]],
    query: str,
    top_k: int,
) -> list[dict[str, Any]]:
    terms = query_terms(query)
    candidates: dict[str, dict[str, Any]] = {}
    for hit in hits:
        chunk_id = str(hit.get("chunk_id", ""))
        if not chunk_id or not isinstance(hit.get("text"), str):
            continue
        overlap = _coverage(terms, hit)
        dense_score = hit.get("dense_score")
        # RRF chỉ dùng để sắp thứ tự; ngưỡng evidence dựa trên cosine hoặc từ khóa thực tế.
        lexical_match = (
            0.5 + 0.5 * overlap
            if overlap > 0 and "bm25" in hit.get("retrieval_ranks", {})
            else 0.0
        )
        confidence = (
            max(float(dense_score or 0), lexical_match)
            if "retrieval_ranks" in hit
            else float(hit["score"])
        )
        ranked = {
            **hit,
            "retrieval_score": hit["score"],
            "score": confidence,
            "query_coverage": overlap,
        }
        previous = candidates.get(chunk_id)
        if previous is None or ranked["score"] > previous["score"]:
            candidates[chunk_id] = ranked
    selected: list[dict[str, Any]] = []
    uncovered = set(terms)
    while candidates and len(selected) < top_k:
        best = max(
            candidates.values(),
            key=lambda hit: (
                hit["score"]
                + 0.25
                * len(uncovered & query_terms(hit["text"]))
                / max(len(terms), 1),
                hit["query_coverage"],
                hit["retrieval_score"],
                hit["chunk_id"],
            ),
        )
        selected.append(best)
        uncovered -= query_terms(best["text"])
        del candidates[best["chunk_id"]]
    # Context Builder dùng score để sắp thứ tự; giữ nguyên ranking sau khi chọn coverage.
    return [
        {**hit, "score": hit["score"] + (top_k - position) * 1e-9}
        for position, hit in enumerate(selected)
    ]


class AdvancedDocumentRetriever:
    """Compose an existing scoped retriever without changing its storage."""

    def __init__(self, base: DocumentRetriever, hop_limit: int) -> None:
        self.base = base
        self.hop_limit = hop_limit

    def search(self, request: RetrievalRequest) -> list[dict[str, Any]]:
        expanded = RetrievalRequest(
            request.query,
            request.user_id,
            request.document_ids,
            request.top_k * 3,
        )
        hits = list(self.base.search(expanded))
        if hits and not any("retrieval_ranks" in hit for hit in hits):
            return hits[:request.top_k]
        parts = query_parts(request.query, self.hop_limit)
        for part in parts[:self.hop_limit]:
            if part == request.query:
                continue
            terms = query_terms(part)
            if not terms or any(_coverage(terms, hit) >= 0.75 for hit in hits):
                continue
            # Mọi hop kế thừa chính xác user và tập tài liệu đã được xác thực.
            additional = RetrievalRequest(
                part,
                request.user_id,
                request.document_ids,
                request.top_k * 3,
            )
            hits.extend(self.base.search(additional))
        return _rank(hits, request.query, request.top_k)

    def list_chunks(
        self,
        user_id: str,
        document_ids: Sequence[str],
        limit: int,
    ) -> list[dict[str, Any]]:
        return self.base.list_chunks(user_id, document_ids, limit)
