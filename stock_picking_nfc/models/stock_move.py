# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.tools import float_compare, float_is_zero, formatLang


class StockMove(models.Model):
    _inherit = "stock.move"

    nfc_added = fields.Boolean(
        "Added by NFC",
        copy=False,
        readonly=True,
        help="The line was added to the transfer by scanning an NFC tag.",
    )
    nfc_progress = fields.Char("Scanned", compute="_compute_nfc_progress")
    nfc_progress_state = fields.Selection(
        [
            ("todo", "To scan"),
            ("partial", "Partly scanned"),
            ("done", "Scanned"),
            ("over", "More than the demand"),
        ],
        "Scan progress",
        compute="_compute_nfc_progress",
    )

    @api.depends("picked", "quantity", "product_uom_qty", "product_uom", "state")
    def _compute_nfc_progress(self):
        for move in self:
            if not move.product_id:
                move.nfc_progress = False
                move.nfc_progress_state = False
                continue
            scanned = move._nfc_scanned()
            demand = move.product_uom_qty
            state = move._nfc_progress_state(scanned, demand)
            label = f"{move._nfc_number(scanned)} / {move._nfc_number(demand)}"
            move.nfc_progress = f"✓ {label}" if state == "done" else label
            move.nfc_progress_state = state

    def _nfc_scanned(self):
        """Quantity counted on the line: what is picked («picked» of Odoo 18), or 0."""
        self.ensure_one()
        return self._get_picked_quantity() if self.picked else 0.0

    def _nfc_missing(self):
        """What the line still needs, in the unit of the product (never negative)."""
        self.ensure_one()
        missing = max(self.product_uom_qty - self._nfc_scanned(), 0.0)
        return self.product_uom._compute_quantity(
            missing, self.product_id.uom_id, round=False
        )

    def _nfc_progress_state(self, scanned, demand):
        self.ensure_one()
        rounding = self.product_uom.rounding or 0.01
        if float_is_zero(scanned, precision_rounding=rounding):
            return "todo"
        comparison = float_compare(scanned, demand, precision_rounding=rounding)
        if comparison < 0:
            return "partial"
        return "over" if comparison > 0 else "done"

    def _nfc_number(self, value):
        """1 for one unit, 1,5 for one and a half: what a person writes."""
        if float_is_zero(value - round(value), precision_digits=6):
            return str(round(value))
        text = formatLang(self.env, value, dp="Product Unit of Measure")
        return text.rstrip("0").rstrip(".,")

    def _nfc_set_scanned(self, quantity):
        """Count `quantity` (in the line's unit) as picked.

        The first scan replaces what Odoo had reserved: from then on the line
        holds what was really scanned, and «picked» tells validation so.
        """
        self.ensure_one()
        self.quantity = quantity
        self.picked = True
