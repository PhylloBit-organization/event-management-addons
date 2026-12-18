# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def uninstall_hook(env):
    """Remove the section and note rows before their column disappears.

    They have no product, and once the module is gone Odoo restores the NOT NULL
    constraint on stock_move.product_id: leaving them would make that fail.
    """
    env.cr.execute("DELETE FROM stock_move WHERE display_type IS NOT NULL")
