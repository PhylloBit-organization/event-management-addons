# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""The forms that the assistant fills in for the user: how each field is told to the AI,
and what the AI gives for it, checked before it goes to the browser.

The names of the records are the only thing that is not solved here: they are looked for
in Odoo, as the user (``models/ai_form.py``).
"""

import re
from datetime import datetime, time

from . import names, periods
from .data_query import FALSE, TRUE, QueryError

MAX_OPTIONS = 25
MAX_TEXT = 8000
# A form is not a spreadsheet: from here on, the import of Odoo does it better.
MAX_LINES = 40
MAX_RECORDS = 20
# How a line that is already there is named in the ones that the AI gives.
LINE = "line"

TEXTS = ("char", "text", "html")
NUMBERS = ("integer", "float", "monetary")
LINES = ("one2many", "many2many")
WORDS = {
    "char": "text",
    "text": "long text",
    "html": "long text",
    "integer": "whole number",
    "float": "number",
    "monetary": "amount",
    "boolean": "true or false",
    "date": "date",
    "datetime": "date and time",
    "many2one": "record",
    "many2many": "records",
}
# When only the day is said: the start of a working day.
USUAL_TIME = time(9, 0)
HOUR = re.compile(r"[ T]+(\d{1,2})[:.h](\d{2})(?::\d{2})?\s*$")


def is_fillable(info, columns=()):
    """A field of that type can be filled in by the assistant."""
    return info["type"] in WORDS or info["type"] == "selection" or bool(columns)


def tell(info, columns=()):
    """What can be written in a field, for the AI.

    :param dict info: ``{"type", "options": [(key, label)]}``
    :param columns: the ones of a list of lines: ``[{"ref", "label", "info",
        "required"}]``
    """
    if columns:
        told = [
            f"{column['ref']} {column['label']}"
            f" ({tell(column['info'])}{', required' if column.get('required') else ''})"
            for column in columns
        ]
        return f"lines with {'; '.join(told)}"
    if info["type"] == "selection":
        labels = [str(label) for _key, label in info.get("options", [])]
        more = ["…"] if len(labels) > MAX_OPTIONS else []
        return f"one of: {', '.join(labels[:MAX_OPTIONS] + more)}"
    return WORDS.get(info["type"], "")


def without_templates(columns):
    """The columns of some lines without the one of the product template.

    A sale line has both: the template opens the window of its variants, and the
    variant, which the list keeps folded away, is the one that fills in the line.

    :param columns: ``[{"name", "label", …}]``
    """
    by_name = {column.get("name"): column for column in columns}
    template = by_name.get("product_template_id")
    if not template or "product_id" not in by_name:
        return columns
    known = ("label", "required")
    product = by_name["product_id"] | {key: template.get(key) for key in known}
    return [
        product if column is template else column
        for column in columns
        if column.get("name") != "product_id"
    ]


def check(info, value, today):
    """What the AI gives for a field, as Odoo needs it.

    :param today: the day of the user
    :return: a text, a number, a boolean, the key of an option, a ``date`` or a
        ``datetime`` of the user. For the records, their names: a text or a list
    :raise QueryError: with what is wrong, for the AI
    """
    kind = info["type"]
    if value is None or (isinstance(value, str) and not value.strip()):
        raise QueryError("it has no value")
    if kind in TEXTS:
        return _text(value, kind == "char")
    if kind in NUMBERS:
        number = read_number(value)
        return round(number) if kind == "integer" else number
    if kind == "boolean":
        return _boolean(value)
    if kind == "selection":
        return _option(info.get("options", []), value)
    if kind == "date":
        return _day(value, today)
    if kind == "datetime":
        return _moment(value, today)
    if kind == "many2one":
        return _text(value[0] if isinstance(value, list) and value else value, True)
    if kind == "many2many":
        found = value if isinstance(value, list) else [value]
        return [_text(item, True) for item in found[:MAX_RECORDS] if item]
    raise QueryError("it cannot be filled in from here")


def _text(value, is_line):
    if isinstance(value, dict | list):
        raise QueryError("it is a text")
    text = str(value).strip()[:MAX_TEXT]
    return " ".join(text.split()) if is_line else text


def read_number(value):
    """A number, also as people write it: «1.234,50 €»."""
    if isinstance(value, bool | dict | list):
        raise QueryError(f"'{value}' is not a number")
    if isinstance(value, int | float):
        return float(value)
    text = re.sub(r"[^\d.,+-]", "", str(value))
    if "," in text and "." in text:
        # The last one is the one of the decimals.
        thousands = "." if text.rindex(",") > text.rindex(".") else ","
        text = text.replace(thousands, "")
    for sign in ".,":
        # «1.234.567»: only the thousands are more than one.
        text = text.replace(sign, "") if text.count(sign) > 1 else text
    try:
        return float(text.replace(",", "."))
    except ValueError as error:
        raise QueryError(f"'{value}' is not a number") from error


def _boolean(value):
    text = str(value).strip().lower()
    if text not in TRUE + FALSE:
        raise QueryError(f"'{value}' is not true or false")
    return text in TRUE


def _option(options, value):
    text = str(value).strip().lower()
    for key, label in options:
        if text in (str(key).lower(), str(label).lower()):
            return key
    found = names.only_one(names.rank(value, options))
    if found:
        return found[0]
    labels = ", ".join(str(label) for _key, label in options[:MAX_OPTIONS])
    raise QueryError(f"'{value}' is not one of: {labels}")


def _day(value, today):
    try:
        start, end = periods.resolve(str(value).strip(), today)
    except ValueError:
        start = end = None
    if not start or start != end:
        raise QueryError(
            f"'{value}' is not one day: write it as {today:%Y-%m-%d}, today or tomorrow"
        )
    return start


def _moment(value, today):
    text = str(value).strip()
    hour = HOUR.search(text)
    day = _day(text[: hour.start()] if hour else text, today)
    if not hour:
        return datetime.combine(day, USUAL_TIME)
    try:
        return datetime.combine(day, time(int(hour[1]), int(hour[2])))
    except ValueError as error:
        raise QueryError(f"'{value}' has a wrong time: 09:30") from error


def read_rows(rows, columns, count=0):
    """The lines that the AI gives, by their columns.

    :param rows: ``[{"c1": value}]``, and with ``"line": 2`` the ones that change one
        that is already there
    :param columns: the same as in :func:`tell`
    :param count: how many lines there are that can be changed
    :return: ``[(line, [(column, value)])]``, in the order of the columns; line 0 is a
        new one
    """
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise QueryError('its lines are a list: [{"c1": value, "c2": value}]')
    if not rows:
        raise QueryError("it has no lines")
    if len(rows) > MAX_LINES:
        raise QueryError(f"{MAX_LINES} lines at most")
    known = {column["ref"]: column for column in columns}
    result = []
    for row in rows:
        line = row.get(LINE) or 0
        if line and line not in range(1, count + 1):
            raise QueryError(f"it has no line {line} that you can change")
        wrong = [name for name in row if name not in known and name != LINE]
        if wrong:
            raise QueryError(
                f"it has no column {', '.join(map(str, wrong))}, only "
                f"{', '.join(known)}"
            )
        values = [
            (column, row[ref])
            for ref, column in known.items()
            if row.get(ref) not in (None, "")
        ]
        if values:
            result.append((line, values))
    return result
