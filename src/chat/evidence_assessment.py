"""Describe lexical evidence coverage without equating it with answerability."""
from __future__ import annotations

from dataclasses import dataclass
import re

from src.prompts.context_builder import ContextBundle
from src.retrieval.advanced import query_parts, query_terms


@dataclass(frozen=True)
class EvidenceAssessment:
    status: str
    matched_parts: tuple[str, ...]
    unmatched_parts: tuple[str, ...]
    possible_conflict: bool = False


def assess_evidence(question: str, context: ContextBundle) -> EvidenceAssessment:
    """Report lexical cues per clause, not a semantic sufficiency verdict."""
    parts = query_parts(question, 4)
    if not context.citations:
        return EvidenceAssessment("insufficient", (), parts)
    evidence_terms = query_terms(" ".join(item.excerpt for item in context.citations))
    matched = tuple(part for part in parts if query_terms(part) & evidence_terms)
    unmatched = tuple(part for part in parts if part not in matched)
    if unmatched and matched:
        status = "partial"
    elif unmatched:
        status = "unverified"
    else:
        status = "candidate"
    return EvidenceAssessment(status, matched, unmatched, _possible_conflict(context))


def evidence_guidance(assessment: EvidenceAssessment) -> str:
    guidance = []
    if assessment.status == "partial":
        # Từ khóa vắng mặt chỉ là tín hiệu; mô hình phải kiểm tra ngữ nghĩa trong EVIDENCE.
        guidance.append(
            "Một số vế có thể chưa được chứng minh bởi các đoạn đã chọn. "
            "Kiểm tra từng vế; trả lời phần có căn cứ và nêu rõ phần không có nguồn."
        )
    if assessment.possible_conflict:
        guidance.append(
            "Các nguồn có thể mâu thuẫn; nêu riêng từng quy định có nguồn, "
            "không suy diễn hiệu lực của bản sửa đổi."
        )
    return " ".join(guidance)


def _possible_conflict(context: ContextBundle) -> bool:
    facts: dict[str, set[str]] = {}
    for citation in context.citations:
        for line in citation.excerpt.splitlines():
            label, separator, value = line.partition(":")
            if not separator or not re.search(r"\d", value):
                continue
            facts.setdefault(label.strip().casefold(), set()).add(
                value.strip().casefold()
            )
    return any(len(values) > 1 for values in facts.values())
