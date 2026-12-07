"""Deterministic arithmetic evaluator without executable user code."""
from __future__ import annotations

import ast
from decimal import Decimal, DivisionByZero, InvalidOperation
import re


MAX_EXPRESSION_LENGTH = 200
MAX_ABSOLUTE_VALUE = Decimal("1e15")
MAX_EXPONENT = Decimal("100")
_PERCENTAGE = re.compile(r"(\d+(?:\.\d+)?)%")
_CALCULATION_REQUEST = re.compile(
    r"^\s*(?:tính|tinh|calculate|calc)\s+(.+)$",
    re.IGNORECASE,
)


class CalculationError(ValueError):
    """Raised when an arithmetic expression is unsafe or invalid."""


def calculate(expression: str) -> str:
    """Evaluate basic decimal arithmetic through a strict AST whitelist."""
    normalized = _normalize(expression)
    try:
        tree = ast.parse(normalized, mode="eval")
        result = _evaluate(tree.body)
    except (SyntaxError, InvalidOperation, DivisionByZero, ZeroDivisionError) as error:
        raise CalculationError("Invalid arithmetic expression") from error
    _validate_value(result)
    return _format_decimal(result)


def extract_calculation_expression(question: str) -> str | None:
    """Route arithmetic syntax, not a natural-language word problem."""
    if not isinstance(question, str):
        return None
    match = _CALCULATION_REQUEST.match(question)
    if match is None:
        return None
    expression = match.group(1).strip()
    if not re.search(r"\d", expression):
        return None
    try:
        _normalize(expression)
    except CalculationError:
        return None
    return expression


def _normalize(expression: str) -> str:
    if (
        not isinstance(expression, str)
        or not expression.strip()
        or len(expression) > MAX_EXPRESSION_LENGTH
    ):
        raise CalculationError("Expression is empty or exceeds the limit")
    value = expression.strip()
    # Chỉ bỏ dấu nhóm hàng nghìn khi có cấu trúc rõ ràng, tránh đoán 1.500 là 1500.
    value = re.sub(
        r"(?<!\d)(\d{1,3}(?:\.\d{3}){2,})(?=,\d+|\b)",
        lambda match: match.group(1).replace(".", ""),
        value,
    )
    # Dấu phẩy giữa chữ số là dấu thập phân tiếng Việt, không phải dấu phân cách đối số.
    value = re.sub(r"(?<=\d),(?=\d)", ".", value)
    value = _PERCENTAGE.sub(r"(\1/100)", value)
    if not re.fullmatch(r"[0-9.()+\-*/^\s]+", value):
        raise CalculationError("Expression contains unsupported characters")
    return value.replace("^", "**")


def _evaluate(node: ast.AST) -> Decimal:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _evaluate(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and isinstance(
        node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)
    ):
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Add):
            result = left + right
        elif isinstance(node.op, ast.Sub):
            result = left - right
        elif isinstance(node.op, ast.Mult):
            result = left * right
        elif isinstance(node.op, ast.Div):
            if right == 0:
                raise CalculationError("Division by zero is not allowed")
            result = left / right
        else:
            if right != right.to_integral_value() or abs(right) > MAX_EXPONENT:
                raise CalculationError("Exponent must be a bounded integer")
            if left == 0 and right < 0:
                raise CalculationError("Division by zero is not allowed")
            result = left ** int(right)
        _validate_value(result)
        return result
    raise CalculationError("Expression contains unsupported operations")


def _validate_value(value: Decimal) -> None:
    if not value.is_finite() or abs(value) > MAX_ABSOLUTE_VALUE:
        raise CalculationError("Arithmetic result exceeds the limit")


def _format_decimal(value: Decimal) -> str:
    formatted = format(value.normalize(), "f")
    if "." not in formatted:
        return formatted
    return formatted.rstrip("0").rstrip(".") or "0"
