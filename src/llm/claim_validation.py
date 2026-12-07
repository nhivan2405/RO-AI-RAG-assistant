"""Check explicit claims against the excerpts cited beside each clause."""
from __future__ import annotations

import ast
import re
from collections.abc import Mapping, Sequence
from typing import Any

from src.chat.calculator import CalculationError, _normalize, calculate
from src.chat.grounded_calculation import supports_derived_result
from src.prompts.context_builder import referenced_citation_ids


LITERAL = re.compile(
    r"(?<![\w])(?:[A-Z][A-Z0-9]*-[A-Z0-9-]+|\d+(?:[.,]\d+)*%?)(?![\w])"
)
CLAUSE = re.compile(r"[;!?\n]|,(?!\d)|\.(?!\d)")
CITATION_RUN = re.compile(r"(?<!\\)\[\d+\](?!\()(?:[ \t,]*\[\d+\](?!\())*")
CODE = re.compile(r"(?s)```.*?```|`[^`\n]*`|\[[^\]]*\]\([^)]*\)")
ORDERED_LIST_MARKER = re.compile(
    r"(?m)^[ \t]{0,3}(?:#{1,6}[ \t]+)?(?:\*\*)?\d{1,9}[.)](?:\*\*)?[ \t]+"
)
MARKER = re.compile(r"(?<!\\)\[\d+\](?!\()")
ENTITY = re.compile(r"\b[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})*\b")
ARITHMETIC = r"[-+−(]*\s*\d(?:[\d.,%()+*/×^−\s-]*[\d)%])?"
EQUATION = re.compile(rf"(?<![\w/])(?:{ARITHMETIC})(?:\s*=\s*(?:{ARITHMETIC}))+")
CONVERSION_EQUATION = re.compile(
    r"(?P<expression>\d+(?:[.,]\d+)*\s+[\w-]+\s+(?:to|in|sang)\s+[\w-]+)"
    r"\s*=\s*(?P<result>\d+(?:[.,]\d+)*)\s+(?P<unit>[\w-]+)",
    re.IGNORECASE,
)
CONDITIONS = {
    "exception": ("except", "unless", "ngoại lệ", "trừ", "miễn trừ"),
    "condition": ("only if", "if", "nếu", "chỉ khi", "với điều kiện", "provided"),
    "negation": ("not", "không", "chưa", "không được"),
    "amendment": ("amended", "amendment", "sửa đổi", "thay thế", "cập nhật"),
}


def unsupported_literals(answer: str, citations: Sequence[Mapping[str, Any]]) -> bool:
    """Validate explicit claims and strict semantic heuristics."""
    return _validate_claims(answer, citations, advisory=False)


def confirmed_unsupported_claims(
    answer: str,
    citations: Sequence[Mapping[str, Any]],
) -> bool:
    """Validate literal facts, arithmetic and explicit exceptions."""
    return _validate_claims(answer, citations, advisory=True)


def _validate_claims(
    answer: str,
    citations: Sequence[Mapping[str, Any]],
    advisory: bool,
) -> bool:
    sources = {
        int(item.get("citation_id", index)): str(item.get("excerpt", ""))
        for index, item in enumerate(citations, start=1)
    }
    # Giữ biểu thức Markdown inline để phép tính vẫn được kiểm tra.
    visible = re.sub(
        r"`([^`\n]+)`",
        lambda match: (
            match.group(1)
            if EQUATION.search(match.group(1))
            else match.group(0)
        ),
        answer,
    )
    visible = ORDERED_LIST_MARKER.sub("", CODE.sub("", visible))
    for clause in _claim_clauses(visible):
        ids = referenced_citation_ids(clause)
        claim = MARKER.sub("", clause).strip()
        if not claim or (not ids and _is_missing_evidence_notice(claim)):
            continue
        cited = [
            {"citation_id": citation_id, "excerpt": sources[citation_id]}
            for citation_id in sorted(ids)
            if citation_id in sources
        ]
        evidence = " ".join(item["excerpt"] for item in cited)
        if _unsupported_claim(claim, evidence, cited, advisory=advisory):
            return True
    return False


def _claim_clauses(answer: str) -> list[str]:
    """Associate consecutive claims with the next explicit citation run."""
    clauses: list[str] = []
    for paragraph in re.split(r"\n[ \t]*\n", answer):
        cursor = 0
        prefix = ""
        for marker in CITATION_RUN.finditer(paragraph):
            text = paragraph[cursor:marker.start()]
            ids = referenced_citation_ids(marker.group())
            suffix = " " + " ".join(f"[{item}]" for item in sorted(ids))
            parts = _split_claim_text(text)
            # Citation đứng đầu đoạn chỉ dùng cho phần văn bản theo sau.
            if not parts and cursor == 0:
                prefix = suffix
            elif parts:
                clauses.extend(part + suffix for part in parts)
                prefix = ""
            elif clauses and cursor > 0:
                clauses[-1] += suffix
            cursor = marker.end()
        clauses.extend(part + prefix for part in _split_claim_text(paragraph[cursor:]))
    return clauses


def _split_claim_text(text: str) -> list[str]:
    return [part for part in CLAUSE.split(text) if any(char.isalnum() for char in part)]


def _normalize_arithmetic(expression: str) -> str:
    # Đồng bộ quy tắc nhóm hàng nghìn với grounded_calculation.
    return re.sub(
        r"(?<!\d)\d{1,3}(?:[.,]\d{3}){2,}(?!\d)",
        lambda match: match.group().replace(",", "").replace(".", ""),
        expression.strip().replace("×", "*").replace("−", "-"),
    )


def _arithmetic_tree(expression: str) -> ast.AST | None:
    try:
        return ast.parse(
            _normalize(_normalize_arithmetic(expression)),
            mode="eval",
        ).body
    except (CalculationError, SyntaxError, ValueError):
        return None


def _arithmetic_value(expression: str) -> str | None:
    try:
        return calculate(_normalize_arithmetic(expression))
    except CalculationError:
        return None


def _same_or_simplified(source: ast.AST, target: ast.AST) -> bool:
    """Check a structural rewrite, not just equality of numerical results."""
    if ast.dump(source) == ast.dump(target):
        return True
    if isinstance(source, ast.BinOp) and isinstance(target, ast.BinOp):
        if type(source.op) is type(target.op):
            return (
                _same_or_simplified(source.left, target.left)
                and _same_or_simplified(source.right, target.right)
            )
    if isinstance(source, ast.BinOp) and isinstance(target, ast.Constant):
        left = _arithmetic_value(ast.unparse(source))
        right = _arithmetic_value(ast.unparse(target))
        return left is not None and left == right
    return False


def _source_supports_expression(expression: str, evidence: str) -> bool:
    target = _arithmetic_tree(expression)
    if not isinstance(target, ast.BinOp):
        return False
    # Chỉ xét biểu thức xuất hiện trong đẳng thức nguồn, không coi ngày tháng là công thức.
    for match in EQUATION.finditer(evidence):
        expressions = [part.strip() for part in match.group().split("=")]
        values = [_arithmetic_value(part) for part in expressions]
        if any(value is None for value in values) or len(set(values)) != 1:
            continue
        for expression in expressions:
            tree = _arithmetic_tree(expression)
            if not isinstance(tree, ast.BinOp):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.BinOp) and _same_or_simplified(node, target):
                    return True
    return False


def _verify_equation(
    equation: str,
    evidence: str,
    citations: Sequence[dict[str, Any]],
) -> tuple[bool, set[str]]:
    """Verify every equality and authorize only values in a grounded chain."""
    expressions = [part.strip() for part in equation.split("=")]
    trees = [_arithmetic_tree(part) for part in expressions]
    values = [_arithmetic_value(part) for part in expressions]
    if any(value is None for value in values) or len(set(values)) != 1:
        return False, set()
    if not isinstance(trees[0], ast.BinOp):
        # Không cấp quyền cho số mới chỉ từ đẳng thức giữa các số.
        return True, set()
    first = expressions[0]
    result = values[0]
    if result is None:
        return False, set()
    if not (
        _source_supports_expression(first, evidence)
        or supports_derived_result(first, result, citations)
    ):
        return False, set()
    # Mọi biểu thức trung gian phải là dạng rút gọn hợp lệ hoặc có nguồn riêng.
    for expression, tree in zip(expressions[1:], trees[1:]):
        if not isinstance(tree, ast.BinOp):
            continue
        if not (
            _same_or_simplified(trees[0], tree)
            or _source_supports_expression(expression, evidence)
            or supports_derived_result(expression, result, citations)
        ):
            return False, set()
    return True, {_canonical(value) for value in LITERAL.findall(equation)}


def _unsupported_claim(
    claim: str,
    evidence: str,
    citations: Sequence[dict[str, Any]],
    advisory: bool = False,
) -> bool:
    supported = {_canonical(value) for value in LITERAL.findall(evidence)}
    for match in CONVERSION_EQUATION.finditer(claim):
        result = f"{match.group('result')} {match.group('unit')}"
        if not supports_derived_result(match.group("expression"), result, citations):
            return True
        supported.add(_canonical(match.group("result")))
    for match in EQUATION.finditer(claim):
        valid, derived = _verify_equation(match.group(), evidence, citations)
        if not valid:
            return True
        supported.update(derived)
    if any(_canonical(value) not in supported for value in LITERAL.findall(claim)):
        return True
    if not advisory and any(
        match.group().casefold() not in evidence.casefold()
        for match in ENTITY.finditer(claim)
        if match.start() > 0
    ):
        return True
    claim_text, evidence_text = claim.casefold(), evidence.casefold()
    # Phép trừ số học không phải là ngoại lệ của quy định.
    qualifier_text = re.sub(r"(?<=\d)\s+trừ\s+(?=\d)", " - ", claim_text)
    if _has_phrase(qualifier_text, CONDITIONS["exception"]):
        return not _has_phrase(evidence_text, CONDITIONS["exception"])
    return not advisory and any(
        _has_phrase(claim_text, terms) and not _has_phrase(evidence_text, terms)
        for name, terms in CONDITIONS.items()
        if name != "exception"
    )


def _has_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    return any(
        re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text)
        for phrase in phrases
    )


def _canonical(value: str) -> str:
    return value.casefold().replace(",", ".")


def _is_missing_evidence_notice(claim: str) -> bool:
    text = claim.casefold()
    missing_evidence_phrases = (
        "chưa có nguồn",
        "không có bằng chứng",
        "thiếu bằng chứng",
        "not in the provided evidence",
    )
    return any(phrase in text for phrase in missing_evidence_phrases)
