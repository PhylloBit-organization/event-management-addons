"""The reader without Odoo: schema, engines, clean-up and checks.

Pure Python, tested in ``tests_local``; ``read`` is the whole reading of one
PDF (a second, more careful reading when the numbers do not add up).
"""

import json

from . import checks, engine, normalize, pricing, rounding, schema
from .engine import Call, ClaudeEngine, Engine, ReaderError


def read(
    engine, pdf, company, company_vats=(), hints=None, second_engine=None, today=None
):
    """Read one PDF.

    :returns: ``(reading, checks, calls)``: the best reading, its checks and
        every API call made (one or two).
    :raises ReaderError: when the API could not read it; ``error.calls``
        lists the calls already charged.
    """
    calls = []
    try:
        raw, call = engine.read(pdf, company, hints=hints)
    except ReaderError as error:
        error.calls = [error.call] if error.call else []
        raise
    calls.append(call)
    reading = normalize.normalize(raw)
    found = checks.check(reading, company_vats, today)
    if not checks.needs_second_pass(found) or second_engine is None:
        return reading, found, calls
    try:
        raw2, call2 = second_engine.read(
            pdf,
            company,
            hints=hints,
            previous=json.dumps(raw, ensure_ascii=False, sort_keys=True),
            problems=checks.problems(found),
        )
    except ReaderError as error:
        # The first reading is still worth something (and was charged).
        if error.call:
            calls.append(error.call)
        reading["second_pass"] = "error"
        return reading, found, calls
    calls.append(call2)
    reading2 = normalize.normalize(raw2)
    found2 = checks.check(reading2, company_vats, today)
    if checks.score(found2) <= checks.score(found):
        reading2["second_pass"] = "kept"
        return reading2, found2, calls
    reading["second_pass"] = "rejected"
    return reading, found, calls


__all__ = [
    "Call",
    "ClaudeEngine",
    "Engine",
    "ReaderError",
    "checks",
    "engine",
    "normalize",
    "pricing",
    "read",
    "rounding",
    "schema",
]
