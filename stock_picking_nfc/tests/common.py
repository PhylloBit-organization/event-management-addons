# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.tests import TransactionCase


class NfcCase(TransactionCase):
    """Warehouse, three pieces of equipment with stock, and transfers to scan."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.stock = cls.warehouse.lot_stock_id
        cls.customers = cls.env.ref("stock.stock_location_customers")
        cls.out_type = cls.warehouse.out_type_id
        cls.castle = cls._product("NFC test bouncy castle", "NFCT-HIN-001")
        cls.slide = cls._product("NFC test tobogán acuático", "NFCT-TOB-002")
        cls.chairs = cls._product("NFC test folding chairs", "NFCT-SIL-003")
        for product in cls.castle | cls.slide | cls.chairs:
            cls.env["stock.quant"]._update_available_quantity(product, cls.stock, 20.0)

    @classmethod
    def _product(cls, name, code, **values):
        return cls.env["product.product"].create(
            {
                "name": name,
                "default_code": code,
                "type": "consu",
                "is_storable": True,
                **values,
            }
        )

    def _picking(self, lines=(), origin=False, confirm=True):
        """Delivery with lines [(product, demand)]; origin plays the order."""
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.out_type.id,
                "location_id": self.stock.id,
                "location_dest_id": self.customers.id,
                "origin": origin,
                "move_ids": [
                    Command.create(
                        {
                            "name": product.name,
                            "product_id": product.id,
                            "product_uom_qty": demand,
                            "product_uom": product.uom_id.id,
                            "location_id": self.stock.id,
                            "location_dest_id": self.customers.id,
                        }
                    )
                    for product, demand in lines
                ],
            }
        )
        if confirm:
            picking.action_confirm()
            picking.action_assign()
        return picking

    def _move(self, picking, product):
        return picking.move_ids.filtered(lambda move: move.product_id == product)
