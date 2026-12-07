"""Chọn evidence nguyên vẹn và tạo citation mapping."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import re
from typing import Any, Sequence


METADATA_KEYS = (
    "source", "page", "section", "chunk_id", "document_id", "filename"
)


@dataclass(frozen=True)
class Citation:
    """Citation gắn với một evidence đã chọn."""

    citation_id: int
    metadata: dict[str, Any]
    excerpt: str


@dataclass(frozen=True)
class ContextBundle:
    """Context và citation mapping phục vụ tầng sinh câu trả lời."""

    text: str
    citations: tuple[Citation, ...]
    token_count: int


def build_context(
    hits: Sequence[dict[str, Any]],
    token_budget: int | None = None,
    preserve_order: bool = False,
    question: str | None = None,
    token_counter: Callable[[str], int] | None = None,
) -> ContextBundle:
    """Chọn evidence theo score mà không cắt nội dung hoặc citation."""
    if token_budget is None:
        from src.config import load_config

        token_budget = load_config()["prompts"]["context_token_budget"]
    if token_budget <= 0:
        raise ValueError("token_budget must be positive")

    selected_parts: list[str] = []
    citations: list[Citation] = []
    used_tokens = 0
    ordered_hits = (
        _ordered_unique_evidence(hits)
        if preserve_order
        else _rank_unique_evidence(hits)
    )
    if question and not preserve_order:
        ordered_hits = _coverage_order(ordered_hits, question)
    for hit in ordered_hits:
        citation_id = len(citations) + 1
        evidence = f"[{citation_id}] {hit['text']}"
        evidence_tokens = (
            token_counter(evidence) if token_counter else _count_tokens(evidence)
        )
        if evidence_tokens < 0:
            raise ValueError("token_counter must return a non-negative count")
        # Bỏ toàn bộ evidence quá ngân sách để citation không trỏ vào văn bản bị cắt.
        if used_tokens + evidence_tokens > token_budget:
            continue
        selected_parts.append(evidence)
        citations.append(Citation(citation_id, _extract_metadata(hit), hit["text"]))
        used_tokens += evidence_tokens

    return ContextBundle("\n\n".join(selected_parts), tuple(citations), used_tokens)


def _coverage_order(hits: list[dict[str, Any]], question: str) -> list[dict[str, Any]]:
    """Select diverse evidence before filling the remaining budget by rank."""
    from src.retrieval.advanced import query_parts, query_terms

    remaining = list(hits)
    selected: list[dict[str, Any]] = []
    parts = query_parts(question, 4)
    for part in parts:
        terms = query_terms(part)
        if not terms or not remaining:
            continue
        candidate = max(remaining, key=lambda hit: (
            len(terms & query_terms(hit["text"])) / len(terms),
            float(hit.get("score", 0)),
        ))
        if terms & query_terms(candidate["text"]):
            selected.append(candidate)
            remaining.remove(candidate)
    document_ids = {hit.get("document_id") for hit in selected}
    for hit in list(remaining):
        if hit.get("document_id") and hit.get("document_id") not in document_ids:
            selected.append(hit)
            document_ids.add(hit["document_id"])
            remaining.remove(hit)
    return selected + remaining


def _ordered_unique_evidence(hits: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for hit in hits:
        text = hit.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        key = str(hit.get("chunk_id") or _normalize_text(text))
        if key in seen:
            continue
        seen.add(key)
        unique.append(hit)
    return unique


def _rank_unique_evidence(hits: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    ranked: list[tuple[float, int, dict[str, Any]]] = []
    for position, hit in enumerate(hits):
        text = hit.get("text")
        score = hit.get("score")
        if (
            not isinstance(text, str)
            or not text.strip()
            or not isinstance(score, (int, float))
        ):
            continue
        ranked.append((float(score), position, hit))

    seen_keys: set[str] = set()
    unique_hits: list[dict[str, Any]] = []
    for _, _, hit in sorted(ranked, key=lambda item: (-item[0], item[1])):
        # Dùng text chuẩn hóa khi nguồn chưa có chunk_id ổn định.
        key = str(hit.get("chunk_id") or _normalize_text(hit["text"]))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique_hits.append(hit)
    return unique_hits


def _extract_metadata(hit: dict[str, Any]) -> dict[str, Any]:
    return {
        key: hit[key]
        for key in METADATA_KEYS
        if key in hit and hit[key] is not None
    }


def _normalize_text(text: str) -> str:
    return " ".join(text.split())


def _count_tokens(text: str) -> int:
    return len(text.split())


def referenced_citation_ids(answer: str) -> set[int]:
    """Read citation markers outside Markdown code and links."""
    visible = re.sub(r"(?s)```.*?```|`[^`\n]*`", "", answer)
    return {
        int(match.group(1))
        for match in re.finditer(r"(?<!\\)\[([0-9]+)\](?!\()", visible)
    }


def remove_citation_markers(text: str) -> str:
    """Remove old citation IDs outside code and Markdown links."""
    parts = re.split(r"(?s)(```.*?```|`[^`\n]*`)", text)
    for index in range(0, len(parts), 2):
        parts[index] = re.sub(r"(?<!\\)\[([0-9]+)\](?!\()", "", parts[index])
    return "".join(parts)
