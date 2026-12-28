# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""Exact arithmetic for the AI: a margin, a percentage, the sum of two figures. It works
them out here and not by itself, so that what it says is right to the last cent."""

import ast
import operator
import re
from decimal import Decimal, localcontext

MAX_LENGTH = 400
DIGITS = 40
# What is told: more decimals say nothing.
DECIMALS = 6

OPERATIONS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
SIGNS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
HUNDRED = Decimal(100)


def _round(value, digits=0):
    return round(value, int(digits))


FUNCTIONS = {
    "abs": abs,
    "max": max,
    "min": min,
    # What «21%» becomes.
    "percent": lambda value: value / HUNDRED,
    "round": _round,
    "sum": lambda *values: sum(values),
}


def calculate(text):
    """The result of an expression with numbers, ``+ - * /``, brackets, ``%`` and
    ``round``, ``min``, ``max``, ``sum`` or ``abs``. As in a calculator, «100 + 21%» is
    121.

    :rtype: Decimal
    :raise ValueError: with what is wrong, in words for the AI
    """
    text = str(text or "").strip()
    if not text or len(text) > MAX_LENGTH:
        raise ValueError(f"write an operation of {MAX_LENGTH} characters at most")
    plain = PERCENT.sub(r"percent(\1)", text.replace("×", "*").replace("÷", "/"))
    try:
        tree = ast.parse(plain, mode="eval").body
    except (SyntaxError, ValueError, RecursionError) as error:
        raise ValueError(f"'{text}' is not an operation") from error
    with localcontext() as context:
        context.prec = DIGITS
        try:
            return _short(Decimal(_work_out(tree)))
        except ZeroDivisionError as error:
            raise ValueError("that divides by zero") from error
        except (ArithmeticError, TypeError, RecursionError) as error:
            raise ValueError(f"'{text}' cannot be worked out") from error


def _work_out(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Decimal(str(node.value))
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATIONS:
        left, right = _work_out(node.left), _work_out(node.right)
        if isinstance(node.op, ast.Add | ast.Sub) and _is_percent(node.right):
            right *= left
        return OPERATIONS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in SIGNS:
        return SIGNS[type(node.op)](_work_out(node.operand))
    is_call = isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    if is_call and node.func.id in FUNCTIONS and node.args and not node.keywords:
        return FUNCTIONS[node.func.id](*[_work_out(arg) for arg in node.args])
    raise ValueError(
        "write the numbers with a point for the decimals and nothing for the "
        "thousands: 1234.56"
        if isinstance(node, ast.Tuple)
        else "only numbers, + - * /, brackets, % and round, min, max, sum or abs"
    )


def _is_percent(node):
    return isinstance(node, ast.Call) and getattr(node.func, "id", "") == "percent"


def _short(value):
    """Without the decimals that say nothing: 12.50 is 12.5, and 3.00 is 3."""
    value = round(value, DECIMALS)
    if value == value.to_integral_value():
        return value.quantize(Decimal(1))
    return value.normalize()
