# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models
from odoo.tools import float_compare, float_is_zero


class StockPickingNfcScan(models.Model):
    """One NFC tag counted in a transfer.

    It records what was read and what the scan changed, so that the same tag
    is not counted twice and a scan can be undone exactly.
    """

    _name = "stock.picking.nfc.scan"
    _description = "NFC scan in a transfer"
    _order = "id desc"

    picking_id = fields.Many2one(
        "stock.picking",
        "Transfer",
        required=True,
        index=True,
        ondelete="cascade",
        readonly=True,
    )
    company_id = fields.Many2one(
        related="picking_id.company_id", store=True, index=True
    )
    move_id = fields.Many2one("stock.move", "Line", ondelete="set null", readonly=True)
    product_id = fields.Many2one(
        "product.product", required=True, ondelete="cascade", readonly=True
    )
    tag_text = fields.Char("Text read", readonly=True)
    tag_serial = fields.Char("Serial number", index=True, readonly=True)
    quantity = fields.Float(digits="Product Unit of Measure", readonly=True)
    product_uom_id = fields.Many2one("uom.uom", "Unit", readonly=True)
    progress = fields.Char(
        readonly=True, help="How the line stood right after the scan, e.g. 1 / 4."
    )
    added_line = fields.Boolean(
        "New line", readonly=True, help="The scan added the product to the transfer."
    )
    demand_added = fields.Boolean(
        "Demand raised", readonly=True, help="The scan raised the demand of the line."
    )
    picked_added = fields.Boolean(
        "Counted as picked",
        readonly=True,
        help="The scan counted the quantity as picked (transfers that are not drafts).",
    )
    main_scan_id = fields.Many2one(
        "stock.picking.nfc.scan",
        "Main scan",
        ondelete="cascade",
        index=True,
        readonly=True,
        help="The quantity of one scan was shared among several lines: they are "
        "undone together.",
    )
    part_ids = fields.One2many(
        "stock.picking.nfc.scan", "main_scan_id", "Other lines", readonly=True
    )
    undone = fields.Boolean(readonly=True)
    user_id = fields.Many2one(
        "res.users", "Scanned by", default=lambda self: self.env.user, readonly=True
    )

    def _nfc_total(self):
        """Quantity of the whole scan, in the unit of the product."""
        self.ensure_one()
        return sum(
            scan.product_uom_id._compute_quantity(
                scan.quantity, scan.product_id.uom_id, round=False
            )
            for scan in self | self.part_ids
        )

    def _nfc_revert(self):
        """Undo the scan: its lines go back to what they were before it."""
        self.ensure_one()
        for part in self.part_ids.filtered(lambda scan: not scan.undone):
            part._nfc_revert()
        move = self.move_id
        if move and move.state not in ("done", "cancel"):
            self._nfc_revert_move(move)
        self.undone = True

    def _nfc_revert_move(self, move):
        rounding = move.product_uom.rounding
        demand = move.product_uom_qty
        if self.demand_added:
            demand = max(demand - self.quantity, 0.0)
            if (
                move.nfc_added
                and float_compare(demand, 0.0, precision_rounding=rounding) <= 0
            ):
                # The scan had added the line: it goes away with it.
                if move.state != "draft":
                    move._action_cancel()
                move.unlink()
                return
        if self.picked_added:
            remaining = max(move._nfc_scanned() - self.quantity, 0.0)
            if float_is_zero(remaining, precision_rounding=rounding):
                move.quantity = 0.0
                move.picked = False
            else:
                move.quantity = remaining
        if self.demand_added:
            move.product_uom_qty = demand
        if move.state != "draft" and not move.picked:
            # Nothing counted any more: Odoo reserves the line again, as before.
            move._action_assign()
