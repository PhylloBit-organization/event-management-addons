# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import TransactionCase

SECTION = "line_section"
NOTE = "line_note"


class SectionNoteCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.stock_location = cls.env.ref("stock.stock_location_stock")
        cls.customer_location = cls.env.ref("stock.stock_location_customers")
        cls.picking_type_out = cls.env.ref("stock.picking_type_out")
        cls.unit = cls.env.ref("uom.product_uom_unit")
        cls.chair = cls.env["product.product"].create(
            {"name": "Silla plegable", "is_storable": True}
        )
        cls.table = cls.env["product.product"].create(
            {"name": "Mesa redonda", "is_storable": True}
        )
        quants = cls.env["stock.quant"]
        quants._update_available_quantity(cls.chair, cls.stock_location, 100)
        quants._update_available_quantity(cls.table, cls.stock_location, 100)

    def _picking(self, rows):
        """Outgoing transfer from ``rows``: ``(SECTION|NOTE, text)`` or ``(product, qty)``."""
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.picking_type_out.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.customer_location.id,
            }
        )
        vals_list = []
        for position, (first, second) in enumerate(rows, start=1):
            if first in (SECTION, NOTE):
                vals_list.append(
                    picking._prepare_display_move_vals(first, second, sequence=position * 10)
                )
            else:
                vals_list.append(
                    {
                        "picking_id": picking.id,
                        "name": first.name,
                        "product_id": first.id,
                        "product_uom": first.uom_id.id,
                        "product_uom_qty": second,
                        "location_id": self.stock_location.id,
                        "location_dest_id": self.customer_location.id,
                        "sequence": position * 10,
                    }
                )
        self.env["stock.move"].create(vals_list)
        return picking

    def _without_display_rows(self, rows):
        """The same transfer as ``_picking(rows)``, without its sections and notes."""
        return self._picking([row for row in rows if row[0] not in (SECTION, NOTE)])

    @staticmethod
    def _availability(picking):
        """What the transfer form and list read when they open a transfer."""
        picking.invalidate_recordset(
            ["products_availability", "products_availability_state", "show_check_availability"]
        )
        return picking.read(
            [
                "state",
                "products_availability",
                "products_availability_state",
                "show_check_availability",
                "has_tracking",
            ]
        )[0]

    def _assert_same_availability(self, picking, twin):
        expected = dict(self._availability(twin), id=picking.id)
        self.assertEqual(self._availability(picking), expected)

    @staticmethod
    def _display(picking):
        return picking.move_ids.filtered("display_type").sorted("sequence")

    @staticmethod
    def _texts(moves):
        return [move.name if move.display_type else move.product_id.name for move in moves]
