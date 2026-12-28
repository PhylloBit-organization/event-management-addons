"""The tax of the invoice against the tax Odoo computes.

A database that rounds the tax line by line gets some cents more or less
than a supplier that rounds it once on the base (or the other way round).
That is rounding, not a wrong reading: the tax to book is the invoice's.
"""

from decimal import Decimal

CENT = Decimal("0.01")
MAX_ROUNDING = Decimal("1.00")


def tolerance(line_count):
    """A cent per line, at least one cent and at most one unit."""
    return min(CENT * max(int(line_count or 0), 1), MAX_ROUNDING)


def adjustments(pdf_amounts, odoo_amounts, line_count):
    """``{group: amount of the invoice}`` for the groups to correct.

    Both arguments map a tax group to its amount. All or nothing: a group
    Odoo lacks or a difference over the tolerance is not rounding but another
    problem, and then nothing is corrected (the totals check warns).
    """
    limit = tolerance(line_count)
    result = {}
    for group, printed in pdf_amounts.items():
        if group not in odoo_amounts:
            return {}
        pdf_amount = Decimal(str(printed)).quantize(CENT)
        odoo_amount = Decimal(str(odoo_amounts[group])).quantize(CENT)
        difference = abs(pdf_amount - odoo_amount)
        if difference > limit:
            return {}
        if difference:
            result[group] = pdf_amount
    return result
