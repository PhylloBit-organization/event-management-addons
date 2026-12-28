# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""The figures that the AI writes have to be the ones that Odoo has worked out."""

import re

NUMBER = re.compile(
    r"\d{1,3}(?:[.,'’\u00a0\u202f]\d{3})+(?:[.,]\d+)?(?!\d)|\d+(?:[.,]\d+)?"
)
# «3 bills», «the first 2»: a small number can be a word of the sentence.
SMALL = 10
MAX_BASES = 40


def _readings(text):
    """What a written number can be: 1.234 is a thousand in Spain and not in the USA."""
    plain = re.sub(r"[\s'’\u00a0\u202f]", "", text)
    readings = set()
    for decimal, thousands in ((".", ","), (",", ".")):
        try:
            readings.add(float(plain.replace(thousands, "").replace(decimal, ".")))
        except ValueError:
            continue
    return readings


def numbers_in(text):
    """The numbers of a text: a list with what each one can be."""
    return [_readings(match) for match in NUMBER.findall(text or "")]


def _is_worked_out(value, decimals, close, bases):
    """A sum, a difference or a percentage of two figures of Odoo: the AI has worked it
    out without saying so, and it is right."""
    is_percentage = decimals and value <= 1000
    for one in bases:
        for other in bases:
            if value > 100 and (
                abs(one + other - value) <= close or abs(one - other - value) <= close
            ):
                return True
            if (
                is_percentage
                and other
                and (
                    abs(100 * one / other - value) <= close
                    or abs(100 * abs(one - other) / other - value) <= close
                )
            ):
                return True
    return False


def without(text, wrong):
    """The answer without the sentences that say a wrong figure; what is left can be
    nothing."""
    lines = []
    for line in (text or "").splitlines():
        parts = re.split(r"(?<=[.!?…])\s+(?=[^\s\d])", line)
        kept = [
            part
            for part in parts
            if not any(number in wrong for number in NUMBER.findall(part))
        ]
        if kept or not line.strip():
            lines.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def invented(text, sources, bases=()):
    """The numbers of the text that are in none of the sources.

    A rounded one is right: «12,3 %» for 12.34.

    :param sources: texts and numbers (what the tools and the user have said)
    :param bases: the texts of the tools: what comes out of two of their figures is
        right as well
    """
    known = set()
    for source in sources:
        if isinstance(source, int | float):
            known.add(abs(float(source)))
        else:
            for readings in numbers_in(str(source)):
                known |= readings
    figures = {
        value
        for text_of in bases
        for readings in numbers_in(text_of)
        for value in readings
    }
    # With too many of them anything comes out of two.
    figures = figures if len(figures) <= MAX_BASES else set()
    wrong = []
    for match in NUMBER.findall(text or ""):
        readings = _readings(match)
        if any(value <= SMALL and value.is_integer() for value in readings):
            continue
        decimals = len(re.split(r"[.,]", match)[-1]) if re.search(r"[.,]", match) else 0
        close = 0.5 * 10 ** -(decimals if decimals < 3 else 0) + 1e-9
        is_known = any(
            abs(value - other) <= close for value in readings for other in known
        )
        if not is_known and not any(
            _is_worked_out(value, decimals, close, figures) for value in readings
        ):
            wrong.append(match)
    return wrong
