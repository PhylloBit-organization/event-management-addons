# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""How a quantity is shared among the lines of a product (no Odoo needed)."""


def split_quantity(amount, rooms, can_split=True, tolerance=0.005):
    """Fill the lines in their order with what is still missing in each one.

    :param amount: quantity counted, in the unit of the product
    :param rooms: what each line still needs, in that same unit
    :param can_split: a pile can be shared among lines; one piece cannot
    :return: (what goes to each line, what fits in none of them)
    """
    takes = []
    left = amount
    for room in rooms:
        take = 0.0
        if left > tolerance and room > tolerance:
            if left <= room + tolerance:
                take = left
            elif can_split:
                take = room
        left -= take
        takes.append(take)
    return takes, (left if left > tolerance else 0.0)
