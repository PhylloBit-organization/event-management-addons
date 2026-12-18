# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.stock_picking_section_note.tests.common import (
    NOTE,
    SECTION,
    SectionNoteCommon,
)


@tagged("post_install", "-at_install")
class TestPurchaseSectionNote(SectionNoteCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "Proveedor de prueba"})

    def _confirmed(self):
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    Command.create({"display_type": SECTION, "name": "Material nuevo", "sequence": 1}),
                    Command.create({"product_id": self.chair.id, "product_qty": 10, "sequence": 2}),
                    Command.create({"display_type": NOTE, "name": "Revisar embalaje", "sequence": 3}),
                    Command.create({"display_type": SECTION, "name": "Reposición", "sequence": 4}),
                    Command.create({"product_id": self.table.id, "product_qty": 4, "sequence": 5}),
                ],
            }
        )
        order.button_confirm()
        return order

    @staticmethod
    def _rows(picking):
        moves = picking.move_ids.sorted(lambda m: (m.sequence, m.id))
        return [m.name if m.display_type else m.product_id.name for m in moves]

    def test_open_receipt(self):
        receipt = self._confirmed().picking_ids
        self.env.invalidate_all()
        values = receipt.read(["state", "products_availability", "show_check_availability"])[0]
        self.assertEqual(values["state"], "assigned")

    def test_partial_receipt_with_backorder(self):
        order = self._confirmed()
        receipt = order.picking_ids
        receipt.move_ids.filtered(lambda m: m.product_id == self.chair).picked = True
        receipt.move_ids.filtered(lambda m: m.product_id == self.table).quantity = 0
        action = receipt.button_validate()
        Form(self.env[action["res_model"]].with_context(action["context"])).save().process()

        backorder = receipt.backorder_ids
        self.assertEqual(self._rows(backorder), ["Reposición", "Mesa redonda"])
        self.assertEqual(order.order_line.filtered("product_id").mapped("qty_received"), [10, 0])

        order.order_line.filtered(lambda l: l.name == "Reposición").name = "Reposición almacén"
        self.assertEqual(self._rows(backorder), ["Reposición almacén", "Mesa redonda"])
        self.assertIn("Reposición", self._rows(receipt))

    def test_buyer_edits_and_deletes_a_section(self):
        """Only purchase managers may delete stock moves: deleting the section of
        a confirmed purchase raised an AccessError for a buyer."""
        buyer = new_test_user(
            self.env, login="comprador_secciones", groups="purchase.group_purchase_user"
        )
        order = self._confirmed()
        lines = order.order_line.with_user(buyer)
        lines.filtered(lambda l: l.name == "Reposición").name = "Reposición almacén"
        lines.filtered(lambda l: l.name == "Reposición almacén").unlink()
        rows = self._rows(order.picking_ids)
        self.assertNotIn("Reposición almacén", rows)
        self.assertIn("Mesa redonda", rows)

    def test_receipt_gets_the_sections(self):
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    Command.create({"display_type": SECTION, "name": "Material nuevo", "sequence": 1}),
                    Command.create({"product_id": self.chair.id, "product_qty": 10, "sequence": 2}),
                    Command.create({"display_type": NOTE, "name": "Revisar embalaje", "sequence": 3}),
                    Command.create({"display_type": SECTION, "name": "Reposición", "sequence": 4}),
                    Command.create({"product_id": self.table.id, "product_qty": 4, "sequence": 5}),
                ],
            }
        )
        order.button_confirm()
        receipt = order.picking_ids
        self.assertEqual(len(receipt), 1)
        moves = receipt.move_ids.sorted(lambda m: (m.sequence, m.id))
        self.assertEqual(
            [m.name if m.display_type else m.product_id.name for m in moves],
            ["Material nuevo", "Silla plegable", "Revisar embalaje", "Reposición", "Mesa redonda"],
        )

        receipt.move_ids.filtered("product_id").picked = True
        self.assertIs(receipt.button_validate(), True)
        self.assertEqual(order.order_line.filtered("product_id").mapped("qty_received"), [10, 4])

    def test_line_added_at_the_end_stays_at_the_end(self):
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    Command.create({"display_type": SECTION, "name": "Material nuevo", "sequence": 1}),
                    Command.create({"product_id": self.chair.id, "product_qty": 10, "sequence": 2}),
                    Command.create({"display_type": SECTION, "name": "Reposición", "sequence": 3}),
                    Command.create({"product_id": self.table.id, "product_qty": 4, "sequence": 4}),
                ],
            }
        )
        order.button_confirm()
        order.write(
            {"order_line": [Command.create({"product_id": self.chair.id, "product_qty": 2, "sequence": 5})]}
        )
        receipt = order.picking_ids
        self.assertEqual(len(receipt), 1)
        moves = receipt.move_ids.sorted(lambda m: (m.sequence, m.id))
        self.assertEqual(
            [(m.name if m.display_type else m.product_id.name) for m in moves],
            ["Material nuevo", "Silla plegable", "Reposición", "Mesa redonda", "Silla plegable"],
        )
