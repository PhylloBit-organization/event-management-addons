# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, models

# Context key: the order lines leave the sync to the order's write.
DEFER_SYNC = "section_note_defer_sync"
# Changes of a section or note that its rows in the receipts follow.
DISPLAY_SYNC_FIELDS = {"name", "display_type"}


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def write(self, vals):
        if "order_line" not in vals:
            return super().write(vals)
        # The form saves its line changes one by one: sync once, at the end.
        result = super(PurchaseOrder, self.with_context(**{DEFER_SYNC: True})).write(vals)
        self._sync_picking_display_moves()
        return result

    def _create_picking(self):
        result = super()._create_picking()
        self._sync_picking_display_moves()
        return result

    def _sync_picking_display_moves(self):
        """Mirror the order's sections and notes in its open receipts."""
        for order in self.filtered(lambda o: o.state in ("purchase", "done")):
            pickings = order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
            if pickings:
                pickings._sync_display_moves(
                    order.order_line,
                    "purchase_display_line_id",
                    lambda move: move.purchase_line_id,
                )


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    def _sync_order_display_moves(self):
        if not self.env.context.get(DEFER_SYNC):
            self.order_id._sync_picking_display_moves()

    def _create_or_update_picking(self):
        # New lines and quantity changes on a confirmed purchase.
        result = super()._create_or_update_picking()
        self._sync_order_display_moves()
        return result

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.filtered("display_type")._sync_order_display_moves()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if "sequence" in vals:
            # A reordered order: the receipts show the new order.
            self._sync_order_display_moves()
        elif DISPLAY_SYNC_FIELDS & set(vals):
            self.filtered("display_type")._sync_order_display_moves()
        return result

    def unlink(self):
        display = self.filtered("display_type")
        if display:
            self.env["stock.move"].search(
                [
                    ("purchase_display_line_id", "in", display.ids),
                    ("picking_id.state", "not in", ("done", "cancel")),
                ]
            )._unlink_display_moves()
        return super().unlink()
