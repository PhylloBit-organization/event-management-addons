# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""The structured queries of the data assistant: what is asked, never how.

Neither the AI nor the browser send a domain, SQL or code: they send the name of a
dataset of the catalogue with some of its fields, and everything is checked here before
Odoo works it out with the permissions of the user.

A dataset is ``{"code", "date", "fields": {name: field}}`` and each field::

    {"type": "many2one", "label": "Vendor", "uses": ["filter", "group", "show"],
     "values": {"draft": "Draft"}}

A field of type ``condition`` is not a field of Odoo but something that the company
says with one word («late», «in progress»): a filter that is met or not.
"""

USES = ("filter", "group", "measure", "show")
GRANULARITIES = ("day", "week", "month", "quarter", "year")
OPERATIONS = ("count", "sum", "avg", "min", "max")
DIRECTIONS = ("most", "least")
MAX_ROWS = 20
MAX_SHOWN = 6
# The names that a mistake is told.
MAX_OFFERED = 40

NUMBERS = ("integer", "float", "monetary")
DATES = ("date", "datetime")
TEXTS = ("char", "text", "html")
RELATIONS = ("many2one", "many2many", "one2many")
CONDITION = "condition"
# A figure split by its own records: the works with their amounts.
EACH = "id"
# «How many vendor bills are there»: the code of that question is this one with the code
# of the data, and nobody has to write it.
COUNT = "count:"
GROUPABLE = ("many2one", "selection", "boolean", "char", "many2many", *DATES)
# What can be asked about each type of field, and how it is said in a domain.
EQUALS = {"is": "in", "is_not": "not in"}
COMPARES = {"more": ">", "at_least": ">=", "less": "<", "at_most": "<="}
FILLED = {"filled": "!=", "empty": "="}
CONTAINS = {"contains": "ilike"}
OPERATORS = {
    **{kind: {**EQUALS, **CONTAINS, **FILLED} for kind in (*RELATIONS, *TEXTS)},
    **{kind: {**EQUALS, **COMPARES} for kind in NUMBERS},
    **{kind: {"in_period": "in_period", **COMPARES, **FILLED} for kind in DATES},
    "selection": {**EQUALS, **FILLED},
    "boolean": {"is": "="},
    CONDITION: {"is": "="},
}
ALL_OPERATORS = tuple(dict.fromkeys(name for ops in OPERATORS.values() for name in ops))
TRUE = ("true", "1", "yes", "si", "sí")
FALSE = ("false", "0", "no")


class QueryError(Exception):
    """The query is wrong. The text goes back to the AI, so that it can mend it."""


class TooMuch(QueryError):
    """The query is right, but there is too much data to work it out in time."""


def _names(dataset, use):
    return [name for name, field in dataset["fields"].items() if use in field["uses"]]


def _field(dataset, name, use):
    """The field, if it can be used for that."""
    field = dataset["fields"].get(name)
    if not field or use not in field["uses"]:
        options = ", ".join(_names(dataset, use)[:MAX_OFFERED]) or "none"
        raise QueryError(
            f"'{name}' cannot be used to {use} {dataset['code']}: {options}. With "
            "look_into you see all its fields."
        )
    return field


def _choice(value, options, what, default=""):
    value = value or default
    if value not in options:
        raise QueryError(f"{what} '{value}' is not one of: {', '.join(options)}")
    return value


def _number(value):
    if isinstance(value, bool):
        raise QueryError(f"'{value}' is not a number")
    try:
        return float(value)
    except (TypeError, ValueError) as error:
        raise QueryError(f"'{value}' is not a number") from error


def _boolean(value):
    text = str(value).strip().lower()
    if text not in TRUE + FALSE:
        raise QueryError(f"'{value}' is not true or false")
    return text in TRUE


def _option(field, value):
    """The value of a list: its technical name, or the one that the users read."""
    text = str(value).strip().lower()
    for name, label in field.get("values", {}).items():
        if text in (str(name).lower(), str(label).lower()):
            return name
    options = ", ".join(f"{name} ({label})" for name, label in field["values"].items())
    raise QueryError(f"'{value}' is not one of: {options}")


def _filter_values(field, operator, value):
    """The values of a filter as Odoo needs them, except the names of records."""
    if operator in FILLED:
        return []
    if operator == "in_period":
        return [str(value)]
    if field["type"] == CONDITION:
        # Its name is enough: «late» is «late: yes».
        return [value is None or _boolean(value)]
    values = value if isinstance(value, list) else [value]
    values = [item for item in values if item not in (None, "")]
    if not values:
        raise QueryError("the filter needs a value")
    if len(values) > MAX_ROWS or (len(values) > 1 and operator not in EQUALS):
        raise QueryError("too many values in a filter")
    kind = field["type"]
    if kind in NUMBERS:
        return [_number(item) for item in values]
    if kind == "boolean":
        return [_boolean(values[0])]
    if kind == "selection":
        return [_option(field, item) for item in values]
    return [str(item).strip() for item in values]


def check_filters(dataset, filters):
    """The filters of a query, checked.

    :param filters: ``[{"field", "operator", "value"}]``
    :return: ``[{"field", "operator", "values"}]``
    """
    result = []
    for item in filters or []:
        if not isinstance(item, dict):
            raise QueryError("a filter is {field, operator, value}")
        name = item.get("field")
        field = _field(dataset, name, "filter")
        operators = OPERATORS.get(field["type"], {})
        operator = _choice(item.get("operator"), operators, "operator", "is")
        values = _filter_values(field, operator, item.get("value"))
        result.append({"field": name, "operator": operator, "values": values})
    return result


def check_group(dataset, text):
    """``"date:month"`` → ``("date", "month")``; the month is the default for dates."""
    if not text:
        return "", ""
    if text == EACH:
        return EACH, ""
    name, _sep, unit = str(text).partition(":")
    field = _field(dataset, name, "group")
    if field["type"] not in DATES:
        return name, ""
    return name, _choice(unit, GRANULARITIES, "granularity", "month")


def check_shows(dataset, names):
    """The fields of some records that are going to be read, each one once."""
    if not isinstance(names, list):
        raise QueryError("the fields are a list")
    names = list(dict.fromkeys(str(name) for name in names))[:MAX_SHOWN]
    for name in names:
        _field(dataset, name, "show")
    return names


def check_rank(dataset, name):
    """The figure that puts some records in order: any number that can be shown, also
    the ones that make no sense added up, as a percentage."""
    if name and _field(dataset, name, "show")["type"] not in NUMBERS:
        raise QueryError(f"'{name}' is not a number")
    return name or ""


def check_measure(dataset, operation, measure):
    """What is worked out: ``("count", "")`` or an operation with its measure."""
    operation = _choice(
        operation, OPERATIONS, "operation", "sum" if measure else "count"
    )
    if operation == "count":
        return operation, ""
    field = _field(dataset, measure, "measure")
    if field["type"] not in NUMBERS:
        raise QueryError(f"'{measure}' is not a number")
    return operation, measure


def check_query(dataset, values):
    """A whole query, checked: everything has a value afterwards.

    :param dict values: ``operation, measure, group_by, filters, period, compare_with,
        date_field, order, limit``, all of them optional
    :raise QueryError: with what is wrong
    """
    operation, measure = check_measure(
        dataset, values.get("operation"), values.get("measure")
    )
    group, unit = check_group(dataset, values.get("group_by"))
    period = str(values.get("period") or "")
    compare = str(values.get("compare_with") or "")
    if compare and not period:
        raise QueryError("a comparison needs a period")
    date_field = values.get("date_field") or dataset.get("date") or ""
    if (period or compare) and not date_field:
        raise QueryError(f"{dataset['code']} has no dates")
    another = date_field and date_field != dataset.get("date")
    if another and _field(dataset, date_field, "filter")["type"] not in DATES:
        raise QueryError(f"'{date_field}' is not a date")
    return {
        "dataset": dataset["code"],
        "operation": operation,
        "measure": measure,
        "group": group,
        "unit": unit,
        "filters": check_filters(dataset, values.get("filters")),
        "period": period,
        "compare": compare,
        "date_field": date_field,
        "order": _choice(values.get("order"), DIRECTIONS, "order", "most"),
        "limit": max(1, min(MAX_ROWS, int(_number(values.get("limit") or 10)))),
    }


def choices(dataset):
    """What a form can offer to ask about a dataset: each field with its name.

    :return: ``{"measures", "groups", "shows", "dates": [[name, label]], "fields":
        {name: {"label", "type", "operators", "values"}}}``; the last ones are the
        fields that can be a filter
    """
    fields = dataset["fields"]

    def usable(use, types=None):
        return [
            [name, field["label"]]
            for name, field in fields.items()
            if use in field["uses"] and (types is None or field["type"] in types)
        ]

    return {
        "measures": usable("measure", NUMBERS),
        "groups": usable("group"),
        "by_date": [name for name, _label in usable("group", DATES)],
        "shows": usable("show"),
        "dates": usable("filter", DATES),
        "fields": {
            name: {
                "label": field["label"],
                "type": field["type"],
                "operators": list(OPERATORS[field["type"]]),
                "values": [list(item) for item in field.get("values", {}).items()],
            }
            for name, field in fields.items()
            if "filter" in field["uses"] and field["type"] in OPERATORS
        },
    }


def same_query(expected, got):
    """A query says the same as the expected one: for the accuracy questions.

    Only what the expected one says is compared; the filters, in any order.
    """

    def plain(filters):
        rows = [
            (
                item.get("field"),
                item.get("operator") or "is",
                # A condition without a value is the same as «true».
                sorted(
                    str(value).lower() for value in _as_list(item.get("value", True))
                ),
            )
            for item in filters or []
        ]
        return sorted(rows, key=str)

    for key, value in expected.items():
        if key == "filters":
            if plain(value) != plain(got.get("filters")):
                return False
        elif str(value) != str(got.get(key) or ""):
            return False
    return True


def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]
