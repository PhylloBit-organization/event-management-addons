# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models


class StockMove(models.Model):
    _inherit = "stock.move"

    purchase_display_line_id = fields.Many2one(
        comodel_name="purchase.order.line",
        string="Sección o nota de la compra",
        index="btree_not_null",
        ondelete="set null",
        readonly=True,
        copy=True,
    )
