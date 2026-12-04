"""Deterministic arithmetic evaluator without executable user code."""
from __future__ import annotations

import ast
from decimal import Decimal, DivisionByZero, InvalidOperation
import re


MAX_EXPRESSION_LENGTH = 200
MAX_ABSOLUTE_VALUE = Decimal("1e15")
_PERCENTAGE = re.compile(r"(\d+(?:\.\d+)?)%")
_CALCULATION_REQUEST = re.compile(r"^\s*(?:tính|tinh|calculate|calc)\s+(.+)$", re.IGNORECASE)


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
    """Recognize only explicit natural-language requests containing arithmetic syntax."""
    if not isinstance(question, str):
        return None
    match = _CALCULATION_REQUEST.match(question)
    if match is None:
        return None
    expression = match.group(1).strip()
    return expression if re.search(r"\d", expression) else None


def _normalize(expression: str) -> str:
    if not isinstance(expression, str) or not expression.strip() or len(expression) > MAX_EXPRESSION_LENGTH:
        raise CalculationError("Expression is empty or exceeds the limit")
    value = expression.strip().replace(",", "")
    value = _PERCENTAGE.sub(r"(\1/100)", value)
    if not re.fullmatch(r"[0-9.()+\-*/\s]+", value):
        raise CalculationError("Expression contains unsupported characters")
    return value


def _evaluate(node: ast.AST) -> Decimal:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _evaluate(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Add):
            result = left + right
        elif isinstance(node.op, ast.Sub):
            result = left - right
        elif isinstance(node.op, ast.Mult):
            result = left * right
        else:
            if right == 0:
                raise CalculationError("Division by zero is not allowed")
            result = left / right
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
