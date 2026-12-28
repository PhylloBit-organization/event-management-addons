# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""What the AI can do. None of the tools writes anything in Odoo.

Some of them give the AI what it needs to answer (``LOOK`` and ``DATA``); the others are
the answer itself (``ACT``): the browser does them and the conversation ends there, with
what the assistant says meanwhile (``say``). The ones of ``FILL`` write in the form that
the user has in front, as if they typed it: only the user saves it.
"""

from ..data_query import ALL_OPERATORS, DIRECTIONS, GRANULARITIES, OPERATIONS
from ..periods import EXAMPLES, TOKENS

MAX_STEPS = 12

SAY = {
    "type": "string",
    "description": "What you tell the user at the same time: one short sentence in "
    "their language.",
}
DATASET = {
    "type": "string",
    "description": "The code of a dataset of the catalogue, or one that look_into has "
    "given (all:res.users).",
}
FILTERS = {
    "type": "array",
    "description": "All of them have to be met. For a record, the value is its name as "
    "the user says it, or «me» for the user who asks. A field of type condition only "
    "needs its name. Without filters, everything that the dataset has.",
    "items": {
        "type": "object",
        "properties": {
            "field": {"type": "string"},
            "operator": {"type": "string", "enum": list(ALL_OPERATORS)},
            "value": {
                "description": "A text, a number, true or false, or a list of them. "
                "Nothing for «filled» and «empty»; a period for «in_period»."
            },
        },
        "required": ["field"],
    },
}
PERIOD = {
    "type": "string",
    "description": f"Period of the date of the dataset: {', '.join(TOKENS)}, or "
    f"{EXAMPLES}. Nothing when the user names no period.",
}
DATE_FIELD = {
    "type": "string",
    "description": "Another date of the dataset for the period, when the user asks for "
    "it (the due date, for example).",
}
MEASURE = {
    "type": "string",
    "description": "A field that the dataset can add up: the ones with an m.",
}
OPERATION = {"type": "string", "enum": [name for name in OPERATIONS if name != "count"]}
GROUP = {
    "type": "string",
    "description": "A field to split the figure by. A date can carry its size, as "
    f"date:month ({', '.join(GRANULARITIES)}).",
}
LIMIT = {"type": "integer", "description": "How many rows, 10 at most by default."}


def _tool(name, description, properties, required=()):
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(required),
        },
    }


ACT = [
    _tool(
        "start_guide",
        "Start one guide of the catalogue: you jump to each real button of the screen "
        "and the user learns by doing it. The best answer to «how do I…» when a guide "
        "teaches exactly that.",
        {
            "code": {"type": "string", "description": "The code of the guide."},
            "mode": {
                "type": "string",
                "enum": ["teach", "take"],
                "description": "teach: step by step from the menu. take: straight to "
                "the screen, when the user asks to be taken there.",
            },
            "say": SAY,
        },
        ["code", "mode", "say"],
    ),
    _tool(
        "suggest_guides",
        "Offer two to four guides as buttons, when the question fits several of them "
        "and the user has to choose.",
        {
            "codes": {"type": "array", "items": {"type": "string"}},
            "say": SAY,
        },
        ["codes", "say"],
    ),
    _tool(
        "navigate",
        "Take the user to a menu of Odoo, by its name. For «where is…» and «take me "
        "to…» when no guide teaches it.",
        {
            "menu": {
                "type": "string",
                "description": "The name of the menu, with its app when it helps: "
                "«Inventory, Products».",
            },
            "say": SAY,
        },
        ["menu", "say"],
    ),
    _tool(
        "open_record",
        "Open one record by its name: «open the bill of…», «show me the customer…». "
        "When several can be it, the user gets them as buttons.",
        {
            "dataset": DATASET,
            "name": {"type": "string", "description": "Its name, as the user says it."},
            "say": SAY,
        },
        ["dataset", "name", "say"],
    ),
    _tool(
        "open_view",
        "Open the list of Odoo with some filters, when the user wants to see the "
        "records and not a figure.",
        {
            "dataset": DATASET,
            "view": {"type": "string", "enum": ["list", "pivot", "graph"]},
            "filters": FILTERS,
            "period": PERIOD,
            "date_field": DATE_FIELD,
            "group_by": GROUP,
            "say": SAY,
        },
        ["dataset", "say"],
    ),
    _tool(
        "show_on_screen",
        "Teach the screen that is open, step by step: you jump to each part and "
        "explain it, also the ones of a closed tab. For «how do I fill this in?» and "
        "«what is this?» on a screen without a guide, and to point at the button that "
        "the user has to press. The steps use the refs of <screen>.",
        {
            "steps": {
                "type": "array",
                "description": f"In the order in which the user does them; {MAX_STEPS} "
                "at most, only the ones that matter.",
                "items": {
                    "type": "object",
                    "properties": {
                        "ref": {"type": "string", "description": "p1, p2…"},
                        "text": {
                            "type": "string",
                            "description": "One short sentence: what to do there or "
                            "what it is for. **Bold** for the names of the buttons.",
                        },
                    },
                    "required": ["ref", "text"],
                },
            },
            "say": SAY,
        },
        ["steps", "say"],
    ),
]
FILL = [
    _tool(
        "new_record",
        "Open an empty form to prepare something new for the user: an invoice, an "
        "order, a contact, a task, a meeting… For «make me», «prepare», «register». "
        "You then see its fields and fill them in. If that same form is already open "
        "and empty, go straight to fill_form.",
        {
            "what": {
                "type": "string",
                "description": "The code of its dataset (vendor_bills, tasks…) or, "
                "when it has none, its model (res.users) or the name of the menu that "
                "has those records.",
            },
            "say": SAY,
        },
        ["what", "say"],
    ),
    _tool(
        "fill_form",
        "Write in the form that is open, new or not: its fields and the lines of its "
        "lists. The user sees it written, reviews it and saves it. Call it once, with "
        "everything. What <screen> gives after an «=» is what you have written there "
        "before: give only what changes. In a record that already exists, the records "
        "of a field with several are added to the ones that it has.",
        {
            "fields": {
                "type": "array",
                "description": "The fields, by their refs in <screen>. Nothing for "
                "the ones that you have no value for.",
                "items": {
                    "type": "object",
                    "properties": {
                        "ref": {"type": "string", "description": "p1, p2…"},
                        "value": {
                            "description": "What <screen> says that the field takes: "
                            "a text, a number, true or false, a date as 2026-11-05, "
                            "the label of an option or the name of a record (a list "
                            "of names when it takes several)."
                        },
                    },
                    "required": ["ref", "value"],
                },
            },
            "lines": {
                "type": "array",
                "description": "Lines for the lists of the form, as the products of "
                "an invoice.",
                "items": {
                    "type": "object",
                    "properties": {
                        "ref": {
                            "type": "string",
                            "description": "The ref of the list: p1, p2…",
                        },
                        "rows": {
                            "type": "array",
                            "description": "One object for each line, with its columns "
                            'by their refs: {"c1": "Cement", "c3": 20}. It is a new '
                            "line, unless you give the number of the one that changes: "
                            '{"line": 2, "c3": 25}.',
                            "items": {"type": "object"},
                        },
                    },
                    "required": ["ref", "rows"],
                },
            },
            "say": SAY,
        },
        ["say"],
    ),
]
LOOK = [
    _tool(
        "get_screen_context",
        "The screen that the user has open with the help of each part: its fields, "
        "buttons and tabs, also the fields of the closed tabs. <screen> has the same "
        "without the help.",
        {},
    ),
    _tool(
        "read_screen_data",
        "What is written in the record that is open, with its lines, its activities "
        "and its last messages, or the first rows of the list that is open. For «what "
        "does this say», «is this right», «summarise this». What the user has just "
        "typed and not saved is not there.",
        {},
    ),
    _tool(
        "calculate",
        "An exact sum: a margin, a price without its taxes, the total of several "
        "figures, a percentage.",
        {
            "expression": {
                "type": "string",
                "description": "Numbers with a point for the decimals, + - * /, "
                "brackets and round, min, max, sum or abs, and «1000 + 21%». For "
                "example «round(1210 / 1.21, 2)».",
            }
        },
        ["expression"],
    ),
    _tool(
        "explain_field",
        "What a field is for: its help in Odoo, its type and its options.",
        {
            "field": {"type": "string", "description": "Its label, as it is read."},
            "dataset": {
                "type": "string",
                "description": "Only for a field that is not on the open screen.",
            },
        },
        ["field"],
    ),
    _tool(
        "read_help",
        "Search the manuals of the company, the ones of <manuals>. For the questions "
        "about how the company works, its rules, its steps and what something means. "
        "Several searches with other words find more than one.",
        {
            "question": {
                "type": "string",
                "description": "The words to look for, in the language of the "
                "manuals, or the title of one of their parts.",
            },
            "manual": {
                "type": "string",
                "description": "Its title, as in <manuals>, when one of them is "
                "clearly about that: it is looked for there first.",
            },
        },
        ["question"],
    ),
]
DATA = [
    _tool(
        "look_into",
        "What Odoo has of something that is not in <datasets>, or that is there "
        "without the field that you need: users, taxes, warehouses, price lists, "
        "scheduled actions, stock moves, order lines, when something was "
        "created and by whom… "
        "Any record that the user can open. It gives its code and all its fields, to "
        "use them at once in the other data tools, in open_view and in new_record.",
        {
            "what": {
                "type": "string",
                "description": "How it is called in Odoo («warehouses») or, better if "
                "you know it, its model (stock.warehouse, sale.order.line). For more "
                "fields of a dataset, its code.",
            },
            "about": {
                "type": "string",
                "description": "Which field you look for, when it is one: «cost», "
                "«created on».",
            },
        },
        ["what"],
    ),
    _tool(
        "find_anything",
        "Everything that has a name like that: customers, vendors, works, invoices, "
        "employees, products… For «what do we have about…» and when it is not clear "
        "what something is.",
        {
            "text": {
                "type": "string",
                "description": "A name, a number or a reference, as the user says it.",
            }
        },
        ["text"],
    ),
    _tool(
        "read_record",
        "Everything that one record has: its fields, its lines, its activities and its "
        "last messages. For «tell me about…», «how is … going» and to prepare "
        "something from it.",
        {
            "dataset": DATASET,
            "name": {"type": "string", "description": "Its name, as the user says it."},
        },
        ["dataset", "name"],
    ),
    _tool(
        "count_records",
        "How many records there are, whole or split by a field: «how many bills came "
        "in December», «how many workers has each department».",
        {
            "dataset": DATASET,
            "filters": FILTERS,
            "period": PERIOD,
            "date_field": DATE_FIELD,
            "group_by": GROUP,
        },
        ["dataset"],
    ),
    _tool(
        "aggregate",
        "The sum, the average, the lowest or the highest of a figure, whole or split "
        "by a field.",
        {
            "dataset": DATASET,
            "operation": OPERATION,
            "measure": MEASURE,
            "filters": FILTERS,
            "period": PERIOD,
            "date_field": DATE_FIELD,
            "group_by": GROUP,
        },
        ["dataset", "operation", "measure"],
    ),
    _tool(
        "top_records",
        "The first ones of a ranking. With group_by, who has more (or less): «the 5 "
        "vendors with more bills». Without it, the records themselves: «the 3 largest "
        "orders».",
        {
            "dataset": DATASET,
            "group_by": GROUP,
            "measure": {
                "type": "string",
                "description": "What decides the order. With group_by, a field with "
                "an m or nothing, for how many there are. Without it, any number with "
                "an s.",
            },
            "order": {"type": "string", "enum": list(DIRECTIONS)},
            "limit": LIMIT,
            "filters": FILTERS,
            "period": PERIOD,
            "date_field": DATE_FIELD,
        },
        ["dataset"],
    ),
    _tool(
        "compare_periods",
        "The same figure in two periods, with the difference already worked out.",
        {
            "dataset": DATASET,
            "operation": {"type": "string", "enum": list(OPERATIONS)},
            "measure": MEASURE,
            "period": PERIOD,
            "compare_with": {
                **PERIOD,
                "description": "The other period. «previous»: the one just before, as "
                "last month against this one. «year_before»: the same one a year "
                "earlier. Or any other period.",
            },
            "filters": FILTERS,
            "date_field": DATE_FIELD,
        },
        ["dataset", "period", "compare_with"],
    ),
    _tool(
        "search_records",
        "Find some records and read a few of their fields: «the phone of…», «what is "
        "the cost of the work…», «which bills are late».",
        {
            "dataset": DATASET,
            "text": {
                "type": "string",
                "description": "Words of its name. Nothing to search only by filters.",
            },
            "fields": {
                "type": "array",
                "items": {"type": "string"},
                "description": "The fields that answer the question, 6 at most.",
            },
            "filters": FILTERS,
            "period": PERIOD,
            "date_field": DATE_FIELD,
            "limit": LIMIT,
        },
        ["dataset"],
    ),
]
NAMES = tuple(tool["name"] for tool in [*ACT, *FILL, *LOOK, *DATA])
# The ones of the other lists that read the data too.
OF_DATA = ("open_record", "open_view", "read_screen_data")


def definitions(with_data=True, with_forms=True):
    """The tools of a request, always in the same order: they are kept in the cache."""
    tools = [
        *ACT,
        *(FILL if with_forms else []),
        *LOOK,
        *(DATA if with_data else []),
    ]
    return [tool for tool in tools if with_data or tool["name"] not in OF_DATA]
