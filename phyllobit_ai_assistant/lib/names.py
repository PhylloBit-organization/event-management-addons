# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""Find a record or a menu by the name that somebody says, with its mistakes."""

import re
import unicodedata
from difflib import SequenceMatcher

# Words closer than this are the same word with a mistake.
SAME = 0.8
# The first one is the good one when the second is this far.
CLEAR = 0.12
SMALL_WORDS = frozenset(
    [
        "a",
        "al",
        "de",
        "del",
        "el",
        "en",
        "la",
        "las",
        "lo",
        "los",
        "y",
        "e",
        "o",
        "the",
        "of",
        "and",
        "in",
        "to",
        "for",
        "an",
        "s",
        "sl",
        "sa",
    ]
)


def plain(text):
    """Small letters, without accents nor signs."""
    text = unicodedata.normalize("NFD", str(text or "").casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", text))


def inside(label):
    """A label in the middle of a sentence: «by vendor», but «by VAT»."""
    return label if label[1:2].isupper() else f"{label[:1].lower()}{label[1:]}"


def _words(text):
    words = plain(text).split()
    return [word for word in words if word not in SMALL_WORDS] or words


def _likeness(word, other):
    if word == other:
        return 1.0
    if len(word) > 2 and other.startswith(word):
        return 0.95
    if min(len(word), len(other)) < 4:
        return 0.0
    ratio = SequenceMatcher(None, word, other).ratio()
    return ratio if ratio >= SAME else 0.0


def _coverage(words, others):
    if not words or not others:
        return 0.0
    return sum(max(_likeness(word, other) for other in others) for word in words) / len(
        words
    )


def score(text, name):
    """How much a name is the one that is said, from 0 to 1."""
    if plain(text) == plain(name):
        return 1.0
    asked, has = _words(text), _words(name)
    said = _coverage(asked, has)
    if said < 0.6:
        return 0.0
    # Among the ones that have all the words, the shortest name.
    return said * (0.75 + 0.2 * _coverage(has, asked))


def rank(text, options, limit=6):
    """The options that can be the one that is said, the best ones first.

    :param options: ``[(key, name)]``
    :return: ``[(key, name, score)]``
    """
    found = [(key, name, score(text, name)) for key, name in options]
    found = [item for item in found if item[2] > 0.5]
    found.sort(key=lambda item: (-item[2], len(item[1])))
    return found[:limit]


def only_one(found):
    """The good one of ``rank``, or ``None`` when somebody has to choose."""
    if not found:
        return None
    first = found[0]
    if len(found) == 1 or first[2] - found[1][2] >= CLEAR:
        return first
    # «Acme» among «Acme» and «Acme, Laura»: the company and not its contact.
    exact = first[2] == 1.0 and found[1][2] < 1.0
    return first if exact else None


def rank_menus(text, menus, limit=5):
    """The same for the menus, by their path: the last part is the one that matters.

    :param menus: ``[(xmlid, ["Inventory", "Operations", "Transfers"])]``
    """
    found = []
    asked = _words(text)
    for xmlid, path in menus:
        whole = _coverage(asked, _words(" ".join(path)))
        if whole < 0.6:
            continue
        own = score(path[-1], text)
        found.append((xmlid, " › ".join(path), 0.45 * whole + 0.55 * own))
    found.sort(key=lambda item: (-item[2], len(item[1])))
    return found[:limit]
