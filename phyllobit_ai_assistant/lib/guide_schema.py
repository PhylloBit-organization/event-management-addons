# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""The JSON of a guide: its format, what is wrong in it and what is never pressed.

Pure Python: the guides of the modules, the ones written on the screen, the recorded
ones and the ones made by the AI all go through here. The format is described in
``readme/CONFIGURE.md``.
"""

import re
import unicodedata
from dataclasses import dataclass

STEP_TYPES = ("navigate", "point", "say", "ask", "auto", "end")
WAITS = ("click", "value", "appear", "disappear", "next")
VIEW_TYPES = ("list", "kanban", "form", "calendar", "pivot", "graph", "activity")
MAX_STEPS = 60

CODE = re.compile(r"^[a-z][a-z0-9_]{1,62}$")
XMLID = re.compile(r"^\w+\.[\w.]+$")
# «%(module.action)d» in a selector: the number of that action in this database.
XMLID_NUMBER = re.compile(r"%\((\w+\.[\w.]+)\)d")
# The button of an action as it is in the page, with its number.
ACTION_NUMBER = re.compile(r"(?<=\[name=')\d+(?='\])")

# Elements that write nothing: the only ones the frog can press by itself. The
# browser has the same list and decides in the end (static/src/engine/dom.js).
SAFE_TOKENS = (
    "[data-menu-xmlid",
    ".o_navbar_apps_menu",
    ".o_menu_toggle",
    ".o_mobile_menu_toggle",
    ".o_menu_sections_more",
    ".o_user_menu",
    "[data-menu=settings]",
    ".o_phyllobit_apps_btn",
    ".o_phyllobit_sidebar_home",
    ".o_menu_systray button:has(> .fa-clock-o)",
    ".o_menu_systray button:has(> .fa-circle)",
    ".o_notebook_headers",
    ".o_switch_view",
    ".o_cp_switch_buttons .dropdown-toggle",
    ".o-dropdown--menu .o-dropdown-item:has(> .oi-view-list)",
    ".o_searchview_dropdown_toggler",
    ".o_control_panel button:has(> .fa-search)",
    ".o_filter_menu",
    ".o_group_by_menu",
    ".o_cp_action_menus",
    ".o_control_panel_collapsed_create",
    ".o_button_more",
    ".o_list_button_add",
    ".o-kanban-button-new",
    ".o-calendar-button-new",
    ".btn-time-off",
    ".o_form_button_create",
    ".o_field_x2many_list_row_add",
    ".o_x2m_control_panel .o_cp_buttons button:not([name])",
    ".btn-show-ovn",
    ".o_pai_frog",
    ".o_pai_input",
)
# Always for the user, whatever else the selector says.
WRITE_TOKENS = (
    ".o_form_button_save",
    ".o_list_button_save",
    ".o_form_button_remove",
    ".modal-footer",
    ".o_save_favorite",
    ".o_statusbar_buttons",
    ".o_arrow_button",
    "[type=submit",
)
BUTTON = re.compile(r"(?:^|[\s>+~,(])button(?![\w-])", re.IGNORECASE)
BUTTON_NAME = re.compile(r"\[name[*^$]?=(?:action_|button_|\d)")

# Selectors that break with a translation or when the view changes.
BY_TEXT = re.compile(
    r":contains\(|:has-text\(|:text\(|"
    r"\[(?:title|aria-label|data-tooltip|placeholder|alt|string)[*^$~|]?="
)
BY_POSITION = re.compile(
    r":(?:nth-|first-child|last-child|first-of-type|last-of-type|only-|eq\(|visible)"
)


@dataclass(frozen=True)
class Problem:
    """Something wrong in a guide: ``code`` says what, ``step`` where."""

    code: str
    step: str = ""
    detail: str = ""


def as_list(value):
    """The lines of a text, or the items of a list, without the empty ones."""
    if not value:
        return []
    if isinstance(value, str):
        value = value.splitlines()
    return [line.strip() for line in value if line and line.strip()]


def menus_of(value):
    """The menus where a guide or a step can go, the best one first.

    One is the usual. Several, in a list or separated by commas, when a menu has moved
    from one version to another: the user goes to the first one that they have.
    """
    if isinstance(value, str):
        value = value.split(",")
    return [name.strip() for name in value or [] if name and name.strip()]


def _plain(selector):
    """A selector without quotes nor spaces inside the brackets."""
    return re.sub(r"[\"']|\s+(?=[=\]])", "", selector.replace("[ ", "["))


def is_safe(selector):
    """The frog could press it: it is in the closed list of elements."""
    plain = _plain(selector)
    return any(token in plain for token in SAFE_TOKENS) and not is_write(selector)


def is_write(selector):
    """A button that can write, or one that nobody knows."""
    plain = _plain(selector)
    if any(token in plain for token in WRITE_TOKENS):
        return True
    if BUTTON_NAME.search(plain):
        return True
    known = any(token in plain for token in SAFE_TOKENS)
    return bool(BUTTON.search(plain)) and not known


def selector_problem(selector):
    """The code of what is wrong in a selector, or ``None``."""
    if BY_TEXT.search(selector):
        return "selector_text"
    if BY_POSITION.search(selector):
        return "selector_position"
    closing = {"]": "[", ")": "("}
    stack, quote = [], ""
    for char in selector:
        if quote:
            quote = "" if char == quote else quote
        elif char in "\"'":
            quote = char
        elif char in "[(":
            stack.append(char)
        elif char in closing and (not stack or stack.pop() != closing[char]):
            return "selector_syntax"
    if stack or quote or not re.search(r"[\w\]]", selector):
        return "selector_syntax"
    return None


def normalize_step(step, index):
    """A step with every key, and with its buttons in the hands of the user."""
    step_type = step.get("type") or "point"
    target = as_list(step.get("target"))
    user_only = bool(step.get("user_only")) or any(map(is_write, target))
    default_wait = "click" if step_type in ("point", "auto") else ""
    return {
        "id": step.get("id") or f"step_{index + 1}",
        "type": step_type,
        "text": (step.get("text") or "").strip(),
        "target": target,
        "open": as_list(step.get("open")),
        "wait": step.get("wait") or default_wait,
        "wait_for": as_list(step.get("wait_for")),
        "menu": ", ".join(menus_of(step.get("menu"))),
        "action": step.get("action") or "",
        "goto": step.get("goto") or "",
        "otherwise": step.get("otherwise") or "",
        "auto_allowed": bool(step.get("auto_allowed")) and not user_only,
        "user_only": user_only,
        "optional": bool(step.get("optional") or step.get("otherwise")),
        "options": [
            {
                "label": (option.get("label") or "").strip(),
                "goto": option.get("goto") or "",
                "goto_guide": option.get("goto_guide") or "",
            }
            for option in step.get("options") or []
        ],
    }


def normalize(guide):
    """A guide with every key. It does not change the one it receives."""
    start = guide.get("start") or {}
    return {
        "code": guide.get("code") or "",
        "name": (guide.get("name") or "").strip(),
        "description": (guide.get("description") or "").strip(),
        "keywords": as_list(guide.get("keywords")),
        "sequence": guide.get("sequence") or 100,
        "modules": as_list(guide.get("modules")),
        "without": as_list(guide.get("without")),
        "groups": as_list(guide.get("groups")),
        "start": {
            "menu": ", ".join(menus_of(start.get("menu"))),
            "action": start.get("action") or "",
        },
        "models": as_list(guide.get("models")),
        "views": as_list(guide.get("views")),
        "steps": [
            normalize_step(step, index)
            for index, step in enumerate(guide.get("steps") or [])
        ],
    }


def _without_empty(values):
    return {key: value for key, value in values.items() if value}


def _short(values):
    """The same, and with its menus in a list when there are several."""
    short = _without_empty(values)
    menus = menus_of(values.get("menu"))
    return short | {"menu": menus} if len(menus) > 1 else short


def compact(guide):
    """A normalized guide without what is empty or goes without saying.

    It is easier to read and to copy, and ``normalize`` gives the same guide back.
    """
    steps = []
    for step in guide["steps"]:
        short = _short(step)
        if step["type"] in ("point", "auto") and step["wait"] == "click":
            del short["wait"]
        if step["otherwise"]:
            short.pop("optional", None)
        if any(map(is_write, step["target"])):
            short.pop("user_only", None)
        for key in ("target", "open", "wait_for"):
            if len(step[key]) == 1:
                short[key] = step[key][0]
        if step["options"]:
            short["options"] = [_without_empty(option) for option in step["options"]]
        steps.append(short)
    short = _without_empty(guide | {"start": _short(guide["start"])})
    return {**short, "steps": steps}


def _step_problems(step, ids):
    key = step["id"]
    if step["type"] not in STEP_TYPES:
        return [Problem("step_type", key, step["type"])]
    return [
        *_missing_in(step),
        *_wrong_places(step, ids),
        *_wrong_selectors(step),
    ]


def _missing_in(step):
    """What its type of step needs and does not have."""
    key = step["id"]
    step_type = step["type"]
    if step_type in ("point", "auto") and not step["target"]:
        yield Problem("no_target", key)
    if step_type == "navigate" and not (step["menu"] or step["action"]):
        yield Problem("no_place", key)
    if step_type in ("point", "say", "ask", "end") and not step["text"]:
        yield Problem("no_text", key)
    if step["wait"] and step["wait"] not in WAITS:
        yield Problem("bad_wait", key, step["wait"])
    if step["wait"] == "disappear" and not step["wait_for"]:
        yield Problem("no_wait_for", key)
    if step_type == "ask" and len(step["options"]) < 2:
        yield Problem("few_options", key)


def _wrong_xmlids(place):
    """Of the menus and the action of a place, the ones that are not XML IDs."""
    names = [*menus_of(place["menu"]), place["action"]]
    return [name for name in names if name and not XMLID.match(name)]


def _wrong_places(step, ids):
    """The menus, the steps and the answers that lead nowhere."""
    key = step["id"]
    if step["type"] == "navigate":
        for place in _wrong_xmlids(step):
            yield Problem("bad_xmlid", key, place)
    options = step["options"] if step["type"] == "ask" else []
    for option in options:
        if not option["label"]:
            yield Problem("no_label", key)
        if not (option["goto"] or option["goto_guide"]):
            yield Problem("no_goto", key, option["label"])
    for goto in (
        step["goto"],
        step["otherwise"],
        *(option["goto"] for option in options),
    ):
        if goto and goto not in ids:
            yield Problem("bad_goto", key, goto)


def _wrong_selectors(step):
    """The ones that are not valid and, of those the frog can press, the unsafe."""
    key = step["id"]
    for selector in step["target"] + step["open"] + step["wait_for"]:
        code = selector_problem(selector)
        if code:
            yield Problem(code, key, selector)
    pressed = list(step["open"])
    if step["type"] == "auto" or step["auto_allowed"]:
        pressed += step["target"]
    for selector in pressed:
        if not is_safe(selector):
            yield Problem("not_safe", key, selector)


def check(guide):
    """The problems of a guide already normalized; an empty list if it is right."""
    problems = []
    if not CODE.match(guide["code"]):
        problems.append(Problem("bad_code", detail=guide["code"]))
    if not guide["name"]:
        problems.append(Problem("no_name"))
    for view in guide["views"]:
        if view not in VIEW_TYPES:
            problems.append(Problem("bad_view", detail=view))
    for place in _wrong_xmlids(guide["start"]):
        problems.append(Problem("bad_xmlid", detail=place))
    steps = guide["steps"]
    if not steps:
        problems.append(Problem("no_steps"))
    if len(steps) > MAX_STEPS:
        problems.append(Problem("many_steps", detail=str(MAX_STEPS)))
    ids = [step["id"] for step in steps]
    for repeated in sorted({key for key in ids if ids.count(key) > 1}):
        problems.append(Problem("repeated_step", repeated))
    for step in steps:
        problems += _step_problems(step, ids)
    return problems


def code_from(name):
    """«Entregar una herramienta» → «entregar_una_herramienta»: a code for a guide."""
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    code = re.sub(r"[^a-z0-9]+", "_", plain.lower()).lstrip("_0123456789")
    return code[:48].strip("_")


def portable(selectors, xmlid_of):
    """The opposite of :func:`resolve`: the numbers of this database as XML IDs.

    :param xmlid_of: receives the number of an action and returns its XML ID; without
        it the selector stays as it is, and it only works in this database
    """

    def name_of(match):
        xmlid = xmlid_of(int(match.group()))
        return f"%({xmlid})d" if xmlid else match.group()

    return [ACTION_NUMBER.sub(name_of, selector) for selector in selectors]


def resolve(selectors, number_of):
    """The selectors with the numbers of this database.

    :param number_of: receives an XML ID and returns its number, or a false value
        when it does not exist: that selector is left out
    """
    result = []
    for selector in selectors:
        numbers = {xmlid: number_of(xmlid) for xmlid in XMLID_NUMBER.findall(selector)}
        if all(numbers.values()):
            result.append(
                XMLID_NUMBER.sub(
                    lambda match, numbers=numbers: str(numbers[match.group(1)]),
                    selector,
                )
            )
    return result
