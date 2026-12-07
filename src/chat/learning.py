"""Xác định intent học tập và chuẩn bị evidence tài liệu có giới hạn."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import re
from typing import Any, Literal

from src.prompts.context_builder import ContextBundle, build_context
from src.retrieval.retriever import Retriever

LearningIntent = Literal["qa", "summary", "explanation", "quiz"]
INTENTS = {"qa", "summary", "explanation", "quiz"}


@dataclass(frozen=True)
class LearningPlan:
    intent: LearningIntent
    query: str
    clarifying_question: str | None = None
    topic: str | None = None


def resolve_learning_plan(
    question: str,
    explicit_intent: str | None,
    history: Sequence[Any],
) -> LearningPlan:
    if explicit_intent is not None:
        intent = _validate_intent(explicit_intent)
        topic = _extract_topic(question, intent)
        if intent == "explanation" and not topic and not history:
            return LearningPlan(
                intent,
                question,
                "Bạn muốn tìm hiểu chủ đề hoặc phần nào trong tài liệu? "
                "Nêu tên chủ đề để mình tìm đúng nội dung nhé.",
            )
        return LearningPlan(intent, _follow_up_query(question, history), topic=topic)
    normalized = question.casefold()
    if _is_ambiguous_reference(normalized, history):
        return LearningPlan(
            "qa",
            question,
            "Bạn muốn mình tiếp tục dựa trên tài liệu hay chủ đề nào? "
            "Hãy chọn tài liệu và nêu rõ phần cần làm nhé.",
        )
    intent = _infer_intent(normalized)
    topic = _extract_topic(question, intent)
    if intent == "explanation" and not topic and not history:
        return LearningPlan(
            intent,
            question,
            "Bạn muốn tìm hiểu chủ đề hoặc phần nào trong tài liệu? "
            "Nêu tên chủ đề để mình tìm đúng nội dung nhé.",
        )
    return LearningPlan(intent, _follow_up_query(question, history), topic=topic)


def prepare_evidence(
    intent: LearningIntent,
    hits: Sequence[dict[str, Any]],
    config: Mapping[str, Mapping[str, Any]],
    ordered_hits: Sequence[dict[str, Any]] | None = None,
    question: str | None = None,
) -> tuple[ContextBundle, list[dict[str, Any]]]:
    threshold = float(config["retrieval"]["min_score"])
    top_k = int(config["retrieval"]["top_k"])
    if intent in {"summary", "quiz"} and ordered_hits is not None:
        retrieval_hits = [
            hit
            for hit in ordered_hits
            if isinstance(hit.get("text"), str) and hit["text"].strip()
        ]
    else:
        retrieval_hits = Retriever(threshold).filter_hits(hits, top_k)
    context = build_context(
        retrieval_hits,
        token_budget=int(config["prompts"]["context_token_budget"]),
        preserve_order=intent in {"summary", "quiz"},
        question=question,
    )
    return context, retrieval_hits


def scoped_history(history: Sequence[Any], document_ids: set[str]) -> list[Any]:
    """Keep only cited messages from the current document selection."""
    return [
        message
        for message in history
        if message.citations
        and all(
            citation.get("document_id") in document_ids
            for citation in message.citations
        )
    ]


def _validate_intent(value: str) -> LearningIntent:
    if value not in INTENTS:
        raise ValueError("Learning intent is invalid")
    return value  # type: ignore[return-value]


def _infer_intent(question: str) -> LearningIntent:
    if any(
        term in question
        for term in ("tóm tắt", "tóm lược", "tổng hợp", "khái quát", "tổng kết")
    ):
        return "summary"
    if any(
        term in question
        for term in (
            "giải thích",
            "làm rõ",
            "diễn giải",
            "nói dễ hiểu",
            "dễ hiểu",
            "ví dụ",
        )
    ):
        return "explanation"
    if any(
        term in question
        for term in (
            "câu hỏi ôn tập",
            "tạo câu hỏi",
            "đố",
            "trắc nghiệm",
            "quiz",
            "kiểm tra kiến thức",
        )
    ):
        return "quiz"
    return "qa"


def _extract_topic(question: str, intent: LearningIntent) -> str | None:
    patterns = {
        "explanation": ("giải thích", "làm rõ"),
        "quiz": ("về", "cho phần", "từ phần", "chủ đề sau:"),
        "qa": (),
        "summary": (),
    }
    normalized = question.casefold()
    for phrase in patterns[intent]:
        if phrase in normalized:
            position = normalized.index(phrase)
            # Giữ chủ thể khi yêu cầu giải thích đứng sau câu hỏi chính.
            if intent == "explanation" and question[:position].strip(" :,.?;!"):
                return question.strip()
            topic = question[position + len(phrase):].strip(" :,.?;!")
            topic = re.sub(
                r"^(?:chủ đề(?: sau)?|khái niệm|phần|nội dung)\s*[:,-]?\s*",
                "",
                topic,
                flags=re.IGNORECASE,
            )
            topic = re.sub(
                r"^(?:bằng ngôn ngữ dễ hiểu|bằng ví dụ|một cách dễ hiểu)\s*[:,-]?\s*",
                "",
                topic,
                flags=re.IGNORECASE,
            )
            topic = re.sub(
                r"\s+(?:bằng ngôn ngữ dễ hiểu|bằng ví dụ|một cách dễ hiểu).*$",
                "",
                topic,
                flags=re.IGNORECASE,
            ).strip(" :,.?;!")
            if topic and topic not in {"này", "đó", "điều đó"}:
                return topic
    return None


def _follow_up_query(question: str, history: Sequence[Any]) -> str:
    if not history or not _is_contextual_follow_up(question):
        return question
    recent_parts = [str(message.content)[:400] for message in history[-4:]]
    for message in history[-4:]:
        recent_parts.extend(
            str(citation.get("excerpt", ""))[:300]
            for citation in message.citations
        )
    recent = " ".join(recent_parts)
    return f"{recent} {question}"


def _is_contextual_follow_up(question: str) -> bool:
    normalized = question.casefold().strip()
    return len(normalized.split()) < 8 or any(
        term in normalized
        for term in ("điều đó", "ý trên", "phần này", "chủ đề đó", "nói thêm")
    )


def _is_ambiguous_reference(question: str, history: Sequence[Any]) -> bool:
    has_reference = any(
        term in question
        for term in ("cái đó", "điều đó", "phần đó", "nội dung trên", "tiếp tục")
    )
    if not has_reference:
        return False
    if not history:
        return True
    referenced_documents = {
        str(citation.get("document_id"))
        for message in history
        for citation in message.citations
        if citation.get("document_id")
    }
    return len(referenced_documents) > 1
