# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, models
from odoo.tools import float_is_zero
from odoo.tools.misc import formatLang

from .sale_order import DEFER_SYNC

# Changes of a section or note that its rows in the transfers follow.
DISPLAY_SYNC_FIELDS = {"name", "display_type"}
# Changes of a line shown in the transfers as a note (see _get_transfer_note_text).
NOTE_LINE_SYNC_FIELDS = {"name", "product_uom_qty", "product_uom"}


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _is_transfer_note_line(self):
        """Product line shown in the transfers as a text row.

        Lines typed freely on the order (module ``sale_free_line``) are
        services, so they move no stock, yet the warehouse has to read them in
        their place between the products. Checked by field so that this module
        does not depend on that one.
        """
        self.ensure_one()
        return (
            not self.display_type
            and "is_free_line" in self._fields
            and bool(self.is_free_line)
        )

    def _get_transfer_note_text(self):
        """Text of the row that stands for this line in the transfers, or ''."""
        self.ensure_one()
        if not self._is_transfer_note_line() or float_is_zero(
            self.product_uom_qty, precision_rounding=self.product_uom.rounding or 0.01
        ):
            return ""
        quantity = formatLang(self.env, self.product_uom_qty, dp="Product Unit of Measure")
        return f"{self.name} ({quantity} {self.product_uom.name})"

    def _get_transfer_description(self):
        """Text the order line adds about its product, for the transfers, or ''.

        A product line starts with the product's own description and people
        write below it what the warehouse has to take («Pantalla y mando»).
        Odoo only passes the product to the delivery, so that text was lost.
        When the first line was rewritten too, the whole text is returned.
        """
        self.ensure_one()
        name = (self.name or "").strip()
        if self.display_type or not self.product_id or not name:
            return ""
        line = self.with_context(lang=self.order_id._get_lang())
        default = line._get_sale_order_line_multiline_description_sale().strip()
        if name == default:
            return ""
        if name.startswith(default + "\n"):
            return name.removeprefix(default).strip()
        first, _sep, rest = name.partition("\n")
        if first.strip() not in (line.product_id.display_name, line.product_id.name):
            return name
        rest = rest.strip()
        variants = line._get_sale_order_line_multiline_description_variants().strip()
        if variants and rest.startswith(variants):
            rest = rest.removeprefix(variants).strip()
        return rest

    def _is_kit_line(self):
        """The product is a kit: the delivery moves its components instead.

        The components copy the kit's description, so the text of the line
        would show under each of them. Checked by model so that this module
        does not depend on Manufacturing.
        """
        self.ensure_one()
        if "mrp.bom" not in self.env:
            return False
        boms = self.env["mrp.bom"].sudo()._bom_find(
            self.product_id, company_id=self.company_id.id, bom_type="phantom"
        )
        return bool(boms[self.product_id])

    def _prepare_procurement_values(self, group_id=False):
        # The delivery reads «product + variants»: add what the line says.
        values = super()._prepare_procurement_values(group_id=group_id)
        description = not self._is_kit_line() and self._get_transfer_description()
        if description:
            values["product_description_variants"] = (
                values.get("product_description_variants") or ""
            ) + f"\n{description}"
        return values

    def _sync_order_display_moves(self):
        # Saving the order form syncs once at the end (see sale.order.write).
        if not self.env.context.get(DEFER_SYNC):
            self.order_id._sync_picking_display_moves()

    def _action_launch_stock_rule(self, previous_product_uom_qty=False):
        # Confirmation, new lines and quantity changes create or update the
        # transfers: their sections follow right after.
        result = super()._action_launch_stock_rule(
            previous_product_uom_qty=previous_product_uom_qty
        )
        self._sync_order_display_moves()
        return result

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.filtered(
            lambda line: line.display_type or line._is_transfer_note_line()
        )._sync_order_display_moves()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if "name" in vals:
            # The open transfers show the new description of the product.
            self.filtered(lambda line: not line.display_type).move_ids._sync_sale_line_description()
        if "sequence" in vals:
            # A reordered order: the transfers show the new order.
            self._sync_order_display_moves()
            return result
        changed = set(vals)
        lines = self.browse()
        if DISPLAY_SYNC_FIELDS & changed:
            lines |= self.filtered("display_type")
        if NOTE_LINE_SYNC_FIELDS & changed:
            lines |= self.filtered(lambda line: line._is_transfer_note_line())
        lines._sync_order_display_moves()
        return result

    def unlink(self):
        # Open transfers lose the rows of the deleted lines (sections, notes and
        # lines shown as notes); done ones keep them as history.
        self.env["stock.move"].search(
            [
                ("sale_display_line_id", "in", self.ids),
                ("picking_id.state", "not in", ("done", "cancel")),
            ]
        )._unlink_display_moves()
        return super().unlink()
