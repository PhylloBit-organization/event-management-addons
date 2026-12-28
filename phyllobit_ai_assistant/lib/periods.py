# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""«This month», «2026-11», «2026-T4»… as two dates.

The dates are always worked out here, with the day of the user, and never by the AI.
"""

import calendar
import re
from datetime import date, timedelta

TOKENS = (
    "today",
    "yesterday",
    "tomorrow",
    "this_week",
    "last_week",
    "next_week",
    "this_month",
    "last_month",
    "next_month",
    "this_quarter",
    "last_quarter",
    "this_year",
    "last_year",
    "last_7_days",
    "last_30_days",
    "last_90_days",
    "last_12_months",
    "next_7_days",
    "next_30_days",
    "until_today",
    "from_today",
)
EXAMPLES = (
    "another number as next_60_days or last_6_months, 2026, 2026-Q4, 2026-11, "
    "2026-11-05 or 2026-11-01..2026-11-15"
)
# The ones that a form offers, in the order in which people look for them.
OFFERED = (
    "today",
    "yesterday",
    "tomorrow",
    "this_week",
    "last_week",
    "next_week",
    "this_month",
    "last_month",
    "next_month",
    "this_quarter",
    "last_quarter",
    "this_year",
    "last_year",
    "last_7_days",
    "last_30_days",
    "last_90_days",
    "last_6_months",
    "last_12_months",
    "next_7_days",
    "next_30_days",
    "next_60_days",
    "next_90_days",
    "until_today",
    "from_today",
)
COUNTED = re.compile(r"(last|next)_([1-9]\d{0,3})_days|last_([1-9]\d{0,2})_months")


def _month(year, month):
    """The first and the last day of a month, which can be 0 or 13."""
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def _quarter(year, quarter):
    first = _month(year, quarter * 3 - 2)[0]
    return first, _month(first.year, first.month + 2)[1]


def _of_token(token, today, week_start):
    """The period of a word, for the day of the user."""
    unit = token.partition("_")[2]
    move = {"last": -1, "next": 1}.get(token.partition("_")[0], 0)
    counted = COUNTED.fullmatch(token)
    if counted and counted[2]:
        # Today is one of them.
        others = timedelta(days=int(counted[2]) - 1)
        return (today - others, today) if move < 0 else (today, today + others)
    if counted:
        # The current one and the ones before it, in whole months.
        first = _month(today.year, today.month + 1 - int(counted[3]))[0]
        return first, _month(today.year, today.month)[1]
    if unit == "week":
        first = today - timedelta(days=(today.isoweekday() - week_start) % 7)
        first += timedelta(weeks=move)
        return first, first + timedelta(days=6)
    if unit == "month":
        return _month(today.year, today.month + move)
    if unit == "quarter":
        return _quarter(today.year, (today.month - 1) // 3 + 1 + move)
    if unit == "year":
        return date(today.year + move, 1, 1), date(today.year + move, 12, 31)
    day = today + timedelta(days={"yesterday": -1, "tomorrow": 1}.get(token, 0))
    return {"until_today": (None, today), "from_today": (today, None)}.get(
        token, (day, day)
    )


def _of_text(text):
    """The period of «2026», «2026-Q4», «2026-11» or «2026-11-05»."""
    year = re.fullmatch(r"(\d{4})", text)
    if year:
        return date(int(text), 1, 1), date(int(text), 12, 31)
    quarter = re.fullmatch(r"(\d{4})-?[QqTt]([1-4])", text)
    if quarter:
        return _quarter(int(quarter[1]), int(quarter[2]))
    month = re.fullmatch(r"(\d{4})-(\d{1,2})", text)
    if month and 1 <= int(month[2]) <= 12:
        return _month(int(month[1]), int(month[2]))
    day = date.fromisoformat(text)
    return day, day


def resolve(text, today, week_start=1):
    """The first and the last day of a period; an open side is ``None``.

    :param text: a word of ``TOKENS``, or dates like the ones of ``EXAMPLES``
    :param today: the day of the user
    :param week_start: 1 for Monday … 7 for Sunday
    :raise ValueError: when it is not a period
    """
    text = str(text or "").strip()
    token = text.lower().replace(" ", "_")
    if token in TOKENS or COUNTED.fullmatch(token):
        return _of_token(token, today, week_start)
    sides = [side.strip() for side in re.split(r"\s*(?:\.\.|/)\s*", text)]
    if len(sides) > 2 or not any(sides):
        raise ValueError(text)
    try:
        periods = [_of_text(side) if side else (None, None) for side in sides]
    except ValueError as error:
        raise ValueError(text) from error
    start, end = periods[0][0], periods[-1][1]
    if start and end and start > end:
        raise ValueError(text)
    return start, end


def whole_unit(start, end):
    """ "year", "quarter", "month" or "day" when the dates are exactly one; or ""."""
    if not start or not end:
        return ""
    if start == end:
        return "day"
    if (start.month, start.day, end.month, end.day) == (1, 1, 12, 31):
        return "year" if start.year == end.year else ""
    if (start, end) == _month(start.year, start.month):
        return "month"
    if start.month % 3 == 1 and (start, end) == _quarter(
        start.year, (start.month - 1) // 3 + 1
    ):
        return "quarter"
    return ""


def previous(start, end):
    """The period just before one of the same length: November for December."""
    unit = whole_unit(start, end)
    if unit == "year":
        return _of_text(str(start.year - 1))
    if unit == "quarter":
        return _quarter(start.year, (start.month - 1) // 3)
    if unit == "month":
        return _month(start.year, start.month - 1)
    length = end - start + timedelta(days=1)
    return start - length, end - length


def year_before(start, end):
    """The same period one year earlier: December 2025 for December 2026."""
    if whole_unit(start, end) == "month":
        # A whole February is another whole February.
        return _month(start.year - 1, start.month)
    return _year_before(start), _year_before(end)


def _year_before(day):
    last = calendar.monthrange(day.year - 1, day.month)[1]
    return day.replace(year=day.year - 1, day=min(day.day, last))


# The words of a comparison that are not a period.
BEFORE = {"previous": previous, "year_before": year_before}
