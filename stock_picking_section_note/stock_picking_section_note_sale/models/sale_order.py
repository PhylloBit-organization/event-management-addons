# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models

# Context key: the order lines leave the sync to the order's write.
DEFER_SYNC = "section_note_defer_sync"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def write(self, vals):
        if "order_line" not in vals:
            return super().write(vals)
        # The form saves its line changes one by one (new lines, new sequences,
        # quantities): sync once, when the order is complete.
        result = super(SaleOrder, self.with_context(**{DEFER_SYNC: True})).write(vals)
        self._sync_picking_display_moves()
        return result

    def _sync_picking_display_moves(self):
        """Mirror the order's sections and notes in its open transfers."""
        for order in self.filtered(lambda o: o.state == "sale"):
            pickings = order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
            if pickings:
                pickings._sync_display_moves(
                    order.order_line,
                    "sale_display_line_id",
                    lambda move: move._get_display_source_sale_line(),
                    lambda line: line._get_transfer_note_text(),
                )
