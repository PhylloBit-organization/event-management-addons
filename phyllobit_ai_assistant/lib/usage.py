# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""The overview of the administrators: its columns of days and its lists."""

from datetime import timedelta

from .names import plain

# How many days each period has, and how many of them go in each column.
PERIODS = {7: 1, 30: 1, 84: 7}


def columns(last, days):
    """The first and the last day of each column, up to ``last``."""
    first, width = last - timedelta(days=days - 1), PERIODS[days]
    return [
        (first + timedelta(days=start), first + timedelta(days=start + width - 1))
        for start in range(0, days, width)
    ]


def split(rows, first):
    """How many of each kind there were from ``first`` on, and before it.

    :param rows: ``[(day, kind, number)]``
    :return: ``{"now": {kind: number}, "before": {kind: number}}``
    """
    result = {"now": {}, "before": {}}
    for day, kind, number in rows:
        found = result["now" if day >= first else "before"]
        found[kind] = found.get(kind, 0) + number
    return result


def spread(rows, spans):
    """How many there were in each column, of any kind."""
    return [
        sum(number for day, _kind, number in rows if start <= day <= end)
        for start, end in spans
    ]


def repeated(questions, known=(), limit=6):
    """The questions, the most asked first. Written in another way it is the same one.

    :param questions: ``[(text, day)]``, the last one first
    :param known: the questions that the frog has learned: they are not here any more
    :return: ``[{"text", "times", "last"}]``, with the words of the last time
    """
    known, found = {plain(text) for text in known}, {}
    for text, day in questions:
        key = plain(text) or text
        if key not in known:
            one = found.setdefault(key, {"text": text, "times": 0, "last": day})
            one["times"] += 1
    return sorted(found.values(), key=lambda one: -one["times"])[:limit]


def stuck(lost, left, limit=6):
    """The steps where the users get stuck.

    One that the frog does not find is broken, from the first time. One that the users
    leave can be a coincidence: it counts from the second time.

    :param lost: ``[(guide, step, times)]`` whose element was not on the screen
    :param left: the same, of the steps where the users left the guide
    :return: ``[(guide, step, times, is_lost)]``
    """
    rows = [(*row, True) for row in lost]
    rows += [(*row, False) for row in left if row[2] > 1]
    return sorted(rows, key=lambda row: (-row[2], not row[3]))[:limit]
