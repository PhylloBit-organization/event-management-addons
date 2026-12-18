# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Resync the open deliveries of confirmed sale orders (18.0.1.0.2).

No column changes. Lines added to a confirmed order used to show at the top of
its delivery, and lines typed freely (``sale_free_line``) did not show at all:
put every open delivery back in the order of its sale order. One order failing
does not stop the update.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Texts such as «1,00 Unidades» in the language people use, not the
    # superuser's.
    lang = env.ref("base.user_admin", raise_if_not_found=False).lang or "es_ES"
    env = env(context={"lang": lang})
    pickings = env["stock.picking"].search(
        [("state", "not in", ("done", "cancel")), ("sale_id", "!=", False)]
    )
    orders = pickings.sale_id.filtered(lambda order: order.state == "sale")
    failed = 0
    for order in orders:
        try:
            with cr.savepoint():
                order._sync_picking_display_moves()
        except Exception:
            failed += 1
            _logger.warning(
                "stock_picking_section_note_sale: could not resync %s", order.name, exc_info=True
            )
    _logger.info(
        "stock_picking_section_note_sale: %s orders resynced, %s failed",
        len(orders) - failed,
        failed,
    )
