# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def migrate(cr, version):
    """Tags written before «Written on» existed: their last write is the date."""
    if not version:
        return
    cr.execute(
        "UPDATE product_nfc_tag SET written_on = COALESCE(write_date, create_date)"
    )
