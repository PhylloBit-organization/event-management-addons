# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models

# Pick and pack moves only reach the order line through the next moves.
MAX_CHAIN_DEPTH = 5


class StockMove(models.Model):
    _inherit = "stock.move"

    sale_display_line_id = fields.Many2one(
        comodel_name="sale.order.line",
        string="Sección o nota del pedido",
        index="btree_not_null",
        ondelete="set null",
        readonly=True,
        copy=True,
    )

    def _get_display_source_sale_line(self):
        """Sale order line of a product move, following multi-step deliveries."""
        self.ensure_one()
        move = self
        for _depth in range(MAX_CHAIN_DEPTH):
            if move.sale_line_id:
                return move.sale_line_id
            move = move.move_dest_ids[:1]
            if not move:
                break
        return self.env["sale.order.line"]

    def _get_sale_line_description_picking(self):
        """Description of the move as its order line gives it.

        What Odoo writes on confirming (the product's description for this kind
        of transfer and its variants) plus the text the line adds.
        """
        self.ensure_one()
        line = self.sale_line_id
        product = self.product_id.with_context(lang=self._get_lang())
        description = product._get_description(self.picking_type_id)
        variants = line.with_context(
            lang=line.order_id.partner_id.lang
        )._get_sale_order_line_multiline_description_variants()
        added = line._get_transfer_description()
        return description + (variants or "") + (f"\n{added}" if added else "")

    def _sync_sale_line_description(self):
        """Open moves of an order line follow the line's description."""
        for move in self:
            line = move.sale_line_id
            if (
                not line
                or move.display_type
                or move.product_id != line.product_id
                or move.state in ("done", "cancel")
            ):
                continue
            description = move._get_sale_line_description_picking()
            if (move.description_picking or "") != description:
                # The salesperson changed the order: the transfer follows it
                # even without rights on stock moves.
                move.sudo().description_picking = description
