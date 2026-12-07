"""Bind arithmetic operands to related source facts and units."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Sequence

from src.chat.calculator import CalculationError, calculate
from src.prompts.context_builder import Citation, ContextBundle
from src.retrieval.advanced import query_terms


NUMBER = re.compile(r"(?<![\w])\d+(?:[.,]\d+)*%?(?![\w])")
GROUPED_INTEGER = re.compile(r"(?<!\d)(\d{1,3})([.,])(\d{3}(?:\2\d{3})+)(?!\d)")
UNIT = re.compile(r"(?<=\d)\s+([^\W\d_]+)(?=\s*(?:[+*/)-]|$))", re.UNICODE)
RELATION = re.compile(
    r"(?:=|\b(?:applies to|discount|of|on|per|for|rate|formula|equals?|transmitted|sent at|"
    r"determined by|calculated as|is given by|difference between|power of|"
    r"áp dụng|giảm|cho|của|trên|công thức|bằng|được tính|hiệu giữa|"
    r"lũy thừa|tỷ lệ)\b)",
    re.IGNORECASE,
)
CONVERSION_REQUEST = re.compile(
    r"^\s*(?P<value>\d+(?:[.,]\d+)*)\s+(?P<source>[\w-]+)\s+"
    r"(?:to|in|sang)\s+(?P<target>[\w-]+)\s*$",
    re.IGNORECASE,
)
CONVERSION_FACT = re.compile(
    r"(?<!\w)(?P<source_value>\d+(?:[.,]\d+)*)\s+(?P<source_unit>[\w-]+)\s*"
    r"(?:=|equals?|is|bằng|là|tương đương)\s*"
    r"(?P<target_value>\d+(?:[.,]\d+)*)\s+(?P<target_unit>[\w-]+)(?!\w)",
    re.IGNORECASE,
)
MEASURE = re.compile(r"(?<!\w)(?P<value>\d+(?:[.,]\d+)*)\s+(?P<unit>[\w-]+)(?!\w)")
APPLIES_TO = re.compile(
    r"\b(?:applies to|áp dụng cho|áp dụng với)\s+(?:the\s+)?([\w-]+)|"
    r"\b(?:of|on|for|của|cho)\s+(?:the\s+)?([\w-]+)", re.IGNORECASE
)
GENERIC_ENTITIES = {
    "students", "student", "credits", "credit", "units", "unit",
    "people", "người", "sinh", "viên",
}


def supports_derived_result(
    expression: str,
    result: str,
    citations: Sequence[dict[str, Any]],
) -> bool:
    """Verify a derived value against arithmetic and cited operand relations."""
    # Chuẩn hóa dấu nhóm hàng nghìn trước khi dùng bộ tính AST an toàn.
    arithmetic = re.sub(
        r"(?<!\d)\d{1,3}(?:[.,]\d{3}){2,}(?!\d)",
        lambda match: match.group().replace(",", "").replace(".", ""),
        expression.replace("×", "*"),
    )
    context = ContextBundle("", tuple(Citation(
        int(item["citation_id"]), {}, str(item["excerpt"])
    ) for item in citations), 0)
    try:
        calculated, _ = calculate_from_evidence(arithmetic, context, citations)
        if " " in calculated or " " in result.strip():
            actual_value, _, actual_unit = calculated.partition(" ")
            expected = re.fullmatch(r"\s*(\d+(?:[.,]\d+)*)\s+([\w-]+)\s*", result)
            return bool(
                expected
                and actual_unit.casefold() == expected.group(2).casefold()
                and _numeric_value(actual_value)[0]
                == _numeric_value(expected.group(1))[0]
            )
        return _numeric_value(calculated)[0] == _numeric_value(result)[0]
    except (CalculationError, InvalidOperation, ValueError):
        return False


def calculate_from_evidence(
    expression: str, context: ContextBundle, citations: Sequence[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Calculate only when source spans connect all operands and units."""
    sources = {item.citation_id: item.excerpt for item in context.citations}
    available = [
        (item, sources[item["citation_id"]])
        for item in citations
        if item["citation_id"] in sources
    ]
    if not available:
        raise CalculationError("Missing source evidence for the calculation")
    conversion = CONVERSION_REQUEST.fullmatch(expression)
    if conversion is not None:
        return _convert_grounded_measure(conversion, available)
    units = UNIT.findall(expression)
    if len({unit.casefold() for unit in units}) > 1:
        raise CalculationError("Multiple units require explicit conversion evidence")
    arithmetic = UNIT.sub("", expression)
    operands = NUMBER.findall(arithmetic)
    if len(operands) < 2:
        raise CalculationError("At least two sourced operands are required")
    matched = [_match_operand(value, available) for value in operands]
    if any(match is None for match in matched):
        raise CalculationError("An operand is not supported by selected documents")
    facts = [match for match in matched if match is not None]
    if units and not _unit_bound(facts, operands, units[0]):
        raise CalculationError("The unit is not bound to its source operand")
    if not _related(facts):
        raise CalculationError("The source does not connect these operands")
    result = calculate(arithmetic)
    supporting = list({item["citation_id"]: item for item, _ in facts}.values())
    return f"{result} {units[0]}" if units else result, supporting


def _match_operand(
    operand: str, available: list[tuple[dict[str, Any], str]],
) -> tuple[dict[str, Any], str] | None:
    for item, text in available:
        separators = {match.group(2) for match in GROUPED_INTEGER.finditer(text)}
        expected = _numeric_value_with_grouping(operand, separators)
        for span in re.split(r"[;\n]|(?<!\d)\.(?!\d)", text):
            if any(
                _numeric_value_with_grouping(value, separators) == expected
                for value in NUMBER.findall(span)
            ):
                return item, span
    return None


def _numeric_value_with_grouping(
    value: str, grouping_separators: set[str],
) -> tuple[Decimal, bool]:
    literal = value.rstrip("%")
    if grouping_separators:
        for separator in grouping_separators:
            pattern = rf"\d{{1,3}}(?:{re.escape(separator)}\d{{3}})+"
            if re.fullmatch(pattern, literal):
                literal = literal.replace(separator, "")
                break
    return _numeric_value(literal + ("%" if value.endswith("%") else ""))


def _unit_bound(
    facts: list[tuple[dict[str, Any], str]],
    operands: list[str],
    unit: str,
) -> bool:
    for operand, (_, span) in zip(operands, facts):
        if operand.endswith("%"):
            continue
        pattern = rf"(?<!\w){re.escape(operand)}\s+{re.escape(unit)}\b"
        if re.search(pattern, span, re.IGNORECASE):
            return True
    return False


def _related(facts: list[tuple[dict[str, Any], str]]) -> bool:
    spans = [span for _, span in facts]
    if len(set(spans)) == 1:
        return bool(RELATION.search(spans[0]))
    common = {
        term
        for term in set.intersection(*(query_terms(span) for span in spans))
        if term not in GENERIC_ENTITIES
        and not any(character.isdigit() for character in term)
    }
    targets = {
        value.casefold()
        for span in spans
        for match in APPLIES_TO.finditer(span)
        for value in match.groups()
        if value
    }
    return bool(common & targets)


def _convert_grounded_measure(
    request: re.Match[str],
    available: list[tuple[dict[str, Any], str]],
) -> tuple[str, list[dict[str, Any]]]:
    value = _numeric_value(request.group("value"))[0]
    source_unit = request.group("source").casefold()
    target_unit = request.group("target").casefold()
    measure_sources, conversion_sources, factor = [], [], None
    for item, text in available:
        for span in re.split(r"[;\n]|(?<!\d)\.(?!\d)", text):
            if any(
                _numeric_value(match.group("value"))[0] == value
                and match.group("unit").casefold() == source_unit
                for match in MEASURE.finditer(span)
            ):
                measure_sources.append(item)
            for match in CONVERSION_FACT.finditer(span):
                first_unit = match.group("source_unit").casefold()
                second_unit = match.group("target_unit").casefold()
                first_value = _numeric_value(match.group("source_value"))[0]
                second_value = _numeric_value(match.group("target_value"))[0]
                if first_value == 0:
                    continue
                if (first_unit, second_unit) == (source_unit, target_unit):
                    factor = second_value / first_value
                    conversion_sources.append(item)
                elif (first_unit, second_unit) == (target_unit, source_unit):
                    factor = first_value / second_value if second_value else None
                    conversion_sources.append(item)
    if not measure_sources or not conversion_sources or factor is None:
        raise CalculationError(
            "The selected evidence does not support this unit conversion"
        )
    converted = calculate(f"{value} * {format(factor, 'f')}")
    supporting = {
        item["citation_id"]: item
        for item in measure_sources + conversion_sources
    }
    return f"{converted} {request.group('target')}", list(supporting.values())


def _numeric_value(value: str) -> tuple[Decimal, bool]:
    literal = value.rstrip("%")
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3}){2,}", literal):
        literal = literal.replace(".", "").replace(",", "")
    return Decimal(literal.replace(",", ".")), value.endswith("%")
