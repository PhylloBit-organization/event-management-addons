# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def migrate(cr, version):
    """Tags written before «Written on» existed: the day they were created.

    Not the last write: other changes of the product touch it as well.
    """
    if not version:
        return
    cr.execute(
        "UPDATE product_nfc_tag SET written_on = COALESCE(create_date, write_date)"
    )
