# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Section and note rows inside a transfer.

They are stock moves with a ``display_type``, so they live in the same list as
the products, keep their place (``sequence``) and can be dragged around. To stay
out of every stock computation they are always:

* without product and with a zero demand,
* in Units (several core methods read ``product_uom.rounding`` on every move),
* cancelled: confirmation, reservation, validation, merging, backorders and
  returns already skip cancelled moves. The picking state is corrected in
  ``stock.picking._compute_state``.
"""

from odoo import api, fields, models
from odoo.exceptions import UserError

DISPLAY_TYPES = [("line_section", "Sección"), ("line_note", "Nota")]

# Values a section or note never carries: the stock flow writes some of them on
# every move of a transfer, so they are dropped instead of raising.
DISPLAY_LOCKED_FIELDS = {
    "state",
    "picked",
    "additional",
    "quantity",
    "product_qty",
    "product_uom_qty",
    "product_uom",
    "product_packaging_id",
    "move_line_ids",
    "lot_ids",
}


class StockMove(models.Model):
    _inherit = "stock.move"

    display_type = fields.Selection(
        selection=DISPLAY_TYPES,
        string="Tipo de fila",
        index="btree_not_null",
        help="Sección o nota del albarán: solo texto, sin producto ni cantidad. "
        "No reserva, no se entrega y no pasa a las entregas parciales como "
        "pendiente.",
    )
    # Sections and notes have no product; the SQL constraint below keeps it
    # mandatory for every real move.
    product_id = fields.Many2one(required=False)

    _sql_constraints = [
        (
            "display_type_product_required",
            "CHECK(display_type IS NOT NULL OR product_id IS NOT NULL)",
            "Cada movimiento de stock necesita un producto.",
        ),
        (
            "display_type_without_product",
            "CHECK(display_type IS NULL OR (product_id IS NULL AND product_uom_qty = 0))",
            "Las secciones y notas del albarán no llevan producto ni cantidad.",
        ),
    ]

    # Helpers ---------------------------------------------------------------

    def _without_display(self):
        return self.filtered(lambda move: not move.display_type)

    def _unlink_display_moves(self):
        """Remove mirrored sections and notes.

        Only stock, sale and purchase managers may delete stock moves, while a
        salesperson or a buyer can edit (and delete) the sections of a
        confirmed order: the mirrored rows hold no stock data, so they are
        removed as superuser. Product moves are never touched here.
        """
        display = self.filtered("display_type")
        if display:
            display.sudo().unlink()

    @api.model
    def _get_display_uom(self):
        return self.env.ref("uom.product_uom_unit")

    @api.model
    def _prepare_display_create_vals(self, vals):
        if vals.get("product_id"):
            raise UserError(
                self.env._("Las secciones y notas del albarán no pueden llevar producto.")
            )
        vals = {key: value for key, value in vals.items() if key not in DISPLAY_LOCKED_FIELDS}
        vals.update(
            product_id=False,
            product_uom_qty=0.0,
            product_uom=self._get_display_uom().id,
            state="cancel",
            picked=False,
            additional=False,
        )
        return vals

    # CRUD ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [
            self._prepare_display_create_vals(vals) if vals.get("display_type") else vals
            for vals in vals_list
        ]
        moves = super().create(vals_list)
        # stock.move.create() marks every move of a done transfer as done, and
        # the defaults of stock.move flag any move added to a confirmed transfer
        # as ``additional`` (which makes each save of the transfer confirm it
        # again and run the scheduler): both are added after our values.
        forced = moves.filtered(
            lambda move: move.display_type
            and (move.state != "cancel" or move.picked or move.additional)
        )
        if forced:
            super(StockMove, forced).write(
                {"state": "cancel", "picked": False, "additional": False}
            )
        return moves

    def write(self, vals):
        display = self.filtered("display_type")
        if not display:
            return super().write(vals)
        if vals.get("product_id"):
            raise UserError(
                self.env._("Las secciones y notas del albarán no pueden llevar producto.")
            )
        result = True
        if self - display:
            result = super(StockMove, self - display).write(vals)
        display_vals = {
            key: value for key, value in vals.items() if key not in DISPLAY_LOCKED_FIELDS
        }
        if display_vals:
            super(StockMove, display).write(display_vals)
        return result

    # Computes, onchanges and constraints -----------------------------------

    @api.depends("display_type")
    def _compute_product_uom(self):
        display = self.filtered("display_type")
        if display:
            unit = self._get_display_uom()
            for move in display:
                move.product_uom = move.product_uom or unit
        return super(StockMove, self - display)._compute_product_uom()

    @api.onchange("product_id", "picking_type_id")
    def _onchange_product_id(self):
        # The stock onchange would replace the text with the (empty) product name.
        if self.display_type:
            return None
        return super()._onchange_product_id()

    @api.onchange("product_uom")
    def _onchange_product_uom(self):
        # Without product, the stock onchange would warn about an unsafe unit.
        if self.display_type:
            return None
        return super()._onchange_product_uom()

    @api.constrains("product_uom")
    def _check_uom(self):
        return super(StockMove, self._without_display())._check_uom()

    # Stock flow: sections and notes never take part ------------------------

    def _action_confirm(self, merge=True, merge_into=False):
        return super(StockMove, self._without_display())._action_confirm(
            merge=merge, merge_into=merge_into
        )

    def _action_assign(self, force_qty=False):
        return super(StockMove, self._without_display())._action_assign(force_qty=force_qty)

    def _action_done(self, cancel_backorder=False):
        return super(StockMove, self._without_display())._action_done(
            cancel_backorder=cancel_backorder
        )
