# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Pass the order line descriptions to the open deliveries (18.0.1.0.3).

No column changes. The text written below the product on a sale order line
(«Pantalla y mando») did not reach the delivery. Open product moves of a sale
line get it, unless someone already wrote their own description on the move.
The open deliveries also get their sections and notes again, in the order of
the sale order. One order failing does not stop the update.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def _standard_descriptions(move):
    """Descriptions Odoo writes on its own: replacing them loses nothing."""
    line = move.sale_line_id
    product = move.product_id.with_context(lang=move._get_lang())
    own = product._get_description(move.picking_type_id)
    variants = line.with_context(
        lang=line.order_id.partner_id.lang
    )._get_sale_order_line_multiline_description_variants()
    return {"", own.strip(), (own + (variants or "")).strip(), product.name, product.display_name}


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Texts such as «1,00 Unidades» in the language people use, not the
    # superuser's.
    lang = env.ref("base.user_admin", raise_if_not_found=False).lang or "es_ES"
    env = env(context={"lang": lang})
    moves = env["stock.move"].search(
        [
            ("sale_line_id", "!=", False),
            ("display_type", "=", False),
            ("state", "not in", ("done", "cancel")),
        ]
    )
    described = 0
    for move in moves:
        line = move.sale_line_id
        if move.product_id != line.product_id or not line._get_transfer_description():
            continue
        if (move.description_picking or "").strip() not in _standard_descriptions(move):
            continue
        move.description_picking = move._get_sale_line_description_picking()
        described += 1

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
        "stock_picking_section_note_sale: %s moves got their order line description, "
        "%s orders resynced, %s failed",
        described,
        len(orders) - failed,
        failed,
    )
