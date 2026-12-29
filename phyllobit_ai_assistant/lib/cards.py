# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""An answer of the data assistant in words, for the AI: the same figures as on the card
of the user, already written. And what the user sees in the end: which cards, and what
they can ask next."""

import re

from . import forms

MAX_LINES = 20
# More than these are not an answer.
MAX_CARDS = 3
# What the AI writes at the end when only some of its cards are the answer.
CHOSEN = re.compile(r"\s*\[\s*(?:cards?|tarjetas?)\b([^\]]*)\]", re.IGNORECASE)
# What the AI offers to go on with: a button each.
NEXT = re.compile(r"\s*\[\s*(?:next|siguientes?)\s*:([^\]]*)\]", re.IGNORECASE)
MAX_NEXT = 3
MAX_NEXT_TEXT = 70
# What can be said of a part of a screen, besides its name.
MARKS = ("required", "empty", "readonly", "active", "write")


def as_text(card):
    lines = [_head(card)]
    for row in card["rows"][:MAX_LINES]:
        values = [f"{item['label']}: {item['value']}" for item in row.get("values", [])]
        value = row.get("value") or "; ".join(values)
        if row.get("part"):
            value = f"{value} ({row['part']} of the total)"
        lines.append(f"- {row['label']}: {value}" if value else f"- {row['label']}")
    if card.get("more"):
        lines.append("- … and more, which are not here")
    lines.append(f"Criterion: {card['criterion']}")
    return "\n".join(lines)


def told(text, first, last=None):
    """What the AI reads of its cards; with their numbers, it says which ones to show.

    :param last: the number of the last one, when a tool gives several
    """
    if last is None or last == first:
        return (
            f"{text}\nThe user sees all this on card {first}, with a button to open it."
        )
    return (
        f"{text}\nThe user sees all this on cards {first} to {last}, in that order, "
        "each one with a button to open it."
    )


def chosen(text, cards, only_said=False):
    """The answer without its marks, and the cards that go with it.

    :param bool only_said: only the ones that the AI says: with a form that has just
        been filled in, what was looked up for it (a vendor, a tax) is not the answer
    :return: ``(text, cards)``: the ones that the AI says or, when it says none, the
        last ones; never the same one twice
    """
    numbers = [
        int(number)
        for mark in CHOSEN.findall(text)
        for number in re.findall(r"\d+", mark)
    ]
    text = CHOSEN.sub("", text).strip()
    wanted = [cards[number - 1] for number in numbers if 0 < number <= len(cards)]
    if only_said and not wanted:
        return text, []
    result = []
    for card in wanted or cards:
        if not any(_is_same(card, other) for other in result):
            result.append(card)
    return text, result if wanted else result[-MAX_CARDS:]


def offered(text):
    """The answer without its mark, and what it offers to ask next.

    :return: ``(text, [question])``
    """
    found = [
        " ".join(item.split()).strip("«»\"' ")
        for mark in NEXT.findall(text)
        for item in mark.split("|")
    ]
    found = [item for item in dict.fromkeys(found) if 0 < len(item) <= MAX_NEXT_TEXT]
    return NEXT.sub("", text).strip(), found[:MAX_NEXT]


def _is_same(card, other):
    keys = ("kind", "title", "what", "figure", "criterion", "rows")
    return all(card.get(key) == other.get(key) for key in keys)


def _head(card):
    what = card.get("what") or card.get("title") or "Records"
    if card["kind"] == "compare":
        change = f", {card['change']}" if card["change"] else ""
        return (
            f"{what}: {card['figure']} ({card['period']}) against {card['other']} "
            f"({card['other_period']}). Difference: {card['difference']}{change}"
        )
    if card["kind"] == "records":
        return f"{card['figure']} found: {what}"
    return f"{what}: {card['figure']}"


def screen_as_text(screen, parts, with_help=True):
    """The map of a screen in a few words: labels, never values.

    :param parts: the parts that the browser has read, already cut. The fields that can
        be filled in have their ``info`` and the ones of a list its ``columns``, as
        :func:`forms.tell` wants them. What the assistant itself has written there
        before comes in ``value`` or, for a list, in ``rows``
    :param with_help: also what each part is for
    """
    place = [str(screen.get("view") or "page")]
    place += ["new record"] if screen.get("isNew") else []
    place += ["in a dialog"] if screen.get("dialog") else []
    lines = [f"Screen: {screen.get('title') or ''} ({', '.join(place)})"]
    for part in parts:
        marks = [str(part.get("kind") or "")]
        marks += [mark for mark in ("required", "empty", "readonly") if part.get(mark)]
        marks += ["open"] if part.get("active") else []
        marks += ["only the user presses it"] if part.get("write") else []
        marks += [f"in the closed tab «{part['tab']}»"] if part.get("tab") else []
        text = f"{part['ref']} [{', '.join(marks)}] {part.get('label') or ''}".rstrip()
        if part.get("info"):
            text = f"{text} ({forms.tell(part['info'], part.get('columns', ()))})"
        if part.get("value"):
            text = f"{text} = {part['value']}"
        has_help = with_help and part.get("help")
        lines.append(f"{text} — {part['help']}" if has_help else text)
        rows = part.get("rows") or []
        lines += [f"  line {number}: {row}" for number, row in enumerate(rows, 1)]
    return "\n".join(lines)
