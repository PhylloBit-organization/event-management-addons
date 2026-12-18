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
class TestSaleSectionNote(SectionNoteCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({"name": "Ayuntamiento de prueba"})
        cls.service = cls.env["product.product"].create(
            {"name": "Animación infantil", "type": "service"}
        )

    def _order(self, rows):
        lines = []
        for position, (first, second) in enumerate(rows, start=1):
            if first in (SECTION, NOTE):
                lines.append(
                    Command.create(
                        {"display_type": first, "name": second, "sequence": position}
                    )
                )
            else:
                lines.append(
                    Command.create(
                        {"product_id": first.id, "product_uom_qty": second, "sequence": position}
                    )
                )
        return self.env["sale.order"].create(
            {"partner_id": self.customer.id, "order_line": lines}
        )

    @staticmethod
    def _rows(picking):
        moves = picking.move_ids.sorted(lambda m: (m.sequence, m.id))
        return [move.name if move.display_type else move.product_id.name for move in moves]

    def _confirmed(self):
        order = self._order(
            [
                (NOTE, "Entregar antes de las 9:00"),
                (SECTION, "Zona infantil"),
                (self.service, 1),
                (self.chair, 5),
                (NOTE, "Montar junto al escenario"),
                (SECTION, "Solo servicios"),
                (self.service, 2),
                (SECTION, "Zona comedor"),
                (self.table, 3),
            ]
        )
        order.action_confirm()
        return order

    def test_confirmation_copies_the_sections(self):
        order = self._confirmed()
        picking = order.picking_ids
        self.assertEqual(len(picking), 1)
        # «Solo servicios» moves nothing, so the transfer does not show it.
        self.assertEqual(
            self._rows(picking),
            [
                "Entregar antes de las 9:00",
                "Zona infantil",
                "Silla plegable",
                "Montar junto al escenario",
                "Zona comedor",
                "Mesa redonda",
            ],
        )
        display = picking.move_ids.filtered("display_type")
        self.assertEqual(set(display.mapped("state")), {"cancel"})
        self.assertTrue(all(display.mapped("sale_display_line_id")))
        self.assertEqual(order.order_line.filtered("product_id").mapped("qty_delivered"), [0, 0, 0, 0])

    def test_order_changes_follow(self):
        order = self._confirmed()
        picking = order.picking_ids
        section = order.order_line.filtered(lambda l: l.name == "Zona comedor")
        section.name = "Comedor exterior"
        self.assertIn("Comedor exterior", self._rows(picking))

        new_section = self.env["sale.order.line"].create(
            {"order_id": order.id, "display_type": SECTION, "name": "Zona VIP", "sequence": 50}
        )
        self.assertNotIn("Zona VIP", self._rows(picking))  # Nothing to deliver yet.
        self.env["sale.order.line"].create(
            {"order_id": order.id, "product_id": self.chair.id, "product_uom_qty": 2, "sequence": 51}
        )
        rows = self._rows(picking)
        self.assertIn("Zona VIP", rows)
        self.assertLess(rows.index("Mesa redonda"), rows.index("Zona VIP"))

        new_section.unlink()
        self.assertNotIn("Zona VIP", self._rows(picking))

    # Production error: «Entregas» -> precision_rounding must be positive ---------

    def _open_deliveries(self, order):
        """What the «Entregas» button does: open the transfers and read them."""
        action = order.action_view_delivery()
        pickings = self.env["stock.picking"].browse(action.get("res_id") or order.picking_ids.ids)
        self.env.invalidate_all()
        return pickings, pickings.read(
            ["name", "state", "products_availability", "products_availability_state"]
        )

    def test_open_deliveries_with_a_section_and_a_note(self):
        order = self._order(
            [(SECTION, "Zona infantil"), (self.chair, 5), (NOTE, "Montar junto al escenario")]
        )
        order.action_confirm()
        pickings, values = self._open_deliveries(order)
        self.assertEqual(len(pickings), 1)
        self.assertEqual(values[0]["products_availability_state"], "available")
        self.assertEqual(len(pickings.move_ids.filtered("display_type")), 2)

    def test_open_deliveries_after_editing_the_section(self):
        order = self._confirmed()
        section = order.order_line.filtered(lambda l: l.name == "Zona infantil")
        section.name = "Zona infantil (patio)"
        pickings, values = self._open_deliveries(order)
        self.assertIn("Zona infantil (patio)", self._rows(pickings))
        self.assertEqual(values[0]["products_availability_state"], "available")

    # Partial delivery, return, cancellation ----------------------------------------

    def test_partial_delivery_with_backorder(self):
        order = self._confirmed()
        picking = order.picking_ids
        picking.move_ids.filtered(lambda m: m.product_id == self.chair).picked = True
        picking.move_ids.filtered(lambda m: m.product_id == self.table).quantity = 0
        action = picking.button_validate()
        Form(self.env[action["res_model"]].with_context(action["context"])).save().process()

        backorder = picking.backorder_ids
        self.assertEqual(
            self._rows(backorder),
            ["Entregar antes de las 9:00", "Zona comedor", "Mesa redonda"],
        )
        _pickings, values = self._open_deliveries(order)
        self.assertEqual(len(values), 2)
        storable = order.order_line.filtered(lambda l: l.product_id.is_storable)
        self.assertEqual(storable.mapped("qty_delivered"), [5, 0])

        # The backorder keeps following the order; the done transfer does not.
        order.order_line.filtered(lambda l: l.name == "Zona comedor").name = "Comedor"
        self.assertIn("Comedor", self._rows(backorder))
        self.assertIn("Zona comedor", self._rows(picking))

        backorder.move_ids.filtered("product_id").picked = True
        self.assertIs(backorder.button_validate(), True)
        self.assertEqual(storable.mapped("qty_delivered"), [5, 3])

    def test_return_of_a_delivery(self):
        order = self._confirmed()
        picking = order.picking_ids
        picking.move_ids.filtered("product_id").picked = True
        picking.button_validate()

        wizard = Form(
            self.env["stock.return.picking"].with_context(
                active_id=picking.id, active_model="stock.picking"
            )
        ).save()
        for line in wizard.product_return_moves:
            line.quantity = 1  # to_refund is on by default
        returned = self.env["stock.picking"].browse(wizard.action_create_returns()["res_id"])
        self.assertFalse(returned.move_ids.filtered("display_type"))
        returned.move_ids.picked = True
        returned.button_validate()
        storable = order.order_line.filtered(lambda l: l.product_id.is_storable)
        self.assertEqual(storable.mapped("qty_delivered"), [4, 2])

    def test_cancel_and_duplicate_the_order(self):
        order = self._confirmed()
        picking = order.picking_ids
        order._action_cancel()
        self.assertEqual(picking.state, "cancel")

        copy = order.copy()
        copy.action_confirm()
        self.assertEqual(len(copy.picking_ids), 1)
        self.assertEqual(
            self._rows(copy.picking_ids),
            [
                "Entregar antes de las 9:00",
                "Zona infantil",
                "Silla plegable",
                "Montar junto al escenario",
                "Zona comedor",
                "Mesa redonda",
            ],
        )
        self.assertEqual(
            copy.picking_ids.move_ids.sale_display_line_id.order_id, copy
        )
        # The cancelled transfer of the original is left alone.
        self.assertEqual(picking.state, "cancel")

    # Access rights --------------------------------------------------------------------

    def test_salesperson_edits_and_deletes_a_section(self):
        """Only managers may delete stock moves: deleting the section of a
        confirmed order raised an AccessError for a salesperson."""
        salesperson = new_test_user(
            self.env, login="comercial_secciones", groups="sales_team.group_sale_salesman"
        )
        order = self._confirmed()
        order.user_id = salesperson
        lines = order.order_line.with_user(salesperson)
        lines.filtered(lambda l: l.name == "Zona comedor").name = "Comedor"
        lines.filtered(lambda l: l.name == "Comedor").unlink()
        rows = self._rows(order.picking_ids)
        self.assertNotIn("Comedor", rows)
        self.assertIn("Mesa redonda", rows)

    # Order of the transfer ---------------------------------------------------------

    def _line(self, order, label):
        return order.order_line.filtered(
            lambda l: (l.name if l.display_type else l.product_id.name) == label
        )[:1]

    def test_line_added_at_the_end_stays_at_the_end(self):
        # The form gives a new line the last sequence + 1, which is lower than
        # the renumbered rows of the transfer: it must not jump to the top.
        order = self._confirmed()
        picking = order.picking_ids
        last = max(order.order_line.mapped("sequence"))
        order.write(
            {
                "order_line": [
                    Command.create(
                        {"product_id": self.chair.id, "product_uom_qty": 1, "sequence": last + 1}
                    )
                ]
            }
        )
        self.assertEqual(len(order.picking_ids), 1)
        self.assertEqual(
            self._rows(picking),
            [
                "Entregar antes de las 9:00",
                "Zona infantil",
                "Silla plegable",
                "Montar junto al escenario",
                "Zona comedor",
                "Mesa redonda",
                "Silla plegable",
            ],
        )

    def test_reordered_order_reorders_the_transfer(self):
        order = self._confirmed()
        picking = order.picking_ids
        new_order = [
            "Entregar antes de las 9:00",
            "Zona comedor",
            "Mesa redonda",
            "Zona infantil",
            "Animación infantil",
            "Silla plegable",
            "Montar junto al escenario",
            "Solo servicios",
        ]
        lines = [self._line(order, label) for label in new_order]
        # The second «Animación infantil» (under «Solo servicios») goes last.
        lines.append(order.order_line.filtered(lambda l: l.product_id == self.service)[-1])
        order.write(
            {
                "order_line": [
                    Command.update(line.id, {"sequence": position})
                    for position, line in enumerate(lines, start=1)
                ]
            }
        )
        self.assertEqual(
            self._rows(picking),
            [
                "Entregar antes de las 9:00",
                "Zona comedor",
                "Mesa redonda",
                "Zona infantil",
                "Silla plegable",
                "Montar junto al escenario",
            ],
        )

    def test_section_inserted_above_products_in_one_save(self):
        # As the form saves it: the new section first, then the new sequences.
        order = self._confirmed()
        picking = order.picking_ids
        chair = self._line(order, "Silla plegable")
        following = order.order_line.filtered(lambda l: l.sequence >= chair.sequence)
        commands = [
            Command.create(
                {"display_type": SECTION, "name": "Sillas aparte", "sequence": chair.sequence}
            )
        ]
        commands += [Command.update(line.id, {"sequence": line.sequence + 1}) for line in following]
        order.write({"order_line": commands})
        # «Zona infantil» keeps only a service now, so the transfer drops it.
        self.assertEqual(
            self._rows(picking),
            [
                "Entregar antes de las 9:00",
                "Sillas aparte",
                "Silla plegable",
                "Montar junto al escenario",
                "Zona comedor",
                "Mesa redonda",
            ],
        )

    # Lines typed freely (module sale_free_line) -------------------------------------

    def _free_line_order(self):
        if "is_free_line" not in self.env["sale.order.line"]._fields:
            self.skipTest("sale_free_line is not installed")
        free = self.env.ref("sale_free_line.product_free_line")
        order = self._order(
            [(SECTION, "Zona infantil"), (self.chair, 5), (SECTION, "Zona comedor"), (self.table, 3)]
        )
        order.write(
            {
                "order_line": [
                    Command.create(
                        {
                            "product_id": free.id,
                            "name": "Transporte ida y vuelta",
                            "product_uom_qty": 1,
                            "price_unit": 50,
                            "sequence": 2,  # same as the chairs, created after them
                        }
                    )
                ]
            }
        )
        order.action_confirm()
        free_line = order.order_line.filtered("is_free_line")
        return order, free_line

    def test_free_line_shows_as_a_note_in_its_place(self):
        order, free_line = self._free_line_order()
        text = free_line._get_transfer_note_text()
        self.assertTrue(text.startswith("Transporte ida y vuelta ("))
        self.assertEqual(
            self._rows(order.picking_ids),
            ["Zona infantil", "Silla plegable", text, "Zona comedor", "Mesa redonda"],
        )
        row = order.picking_ids.move_ids.filtered(lambda m: m.sale_display_line_id == free_line)
        self.assertEqual(row.display_type, "line_note")
        self.assertEqual(row.state, "cancel")

    def test_free_line_follows_the_order(self):
        order, free_line = self._free_line_order()
        picking = order.picking_ids
        free_line.write({"name": "Transporte solo ida", "product_uom_qty": 2})
        self.assertIn(free_line._get_transfer_note_text(), self._rows(picking))
        self.assertTrue(free_line._get_transfer_note_text().startswith("Transporte solo ida (2"))
        free_line.product_uom_qty = 0
        self.assertEqual(
            self._rows(picking), ["Zona infantil", "Silla plegable", "Zona comedor", "Mesa redonda"]
        )

    def test_free_line_added_after_confirming(self):
        order, free_line = self._free_line_order()
        free = free_line.product_id
        last = max(order.order_line.mapped("sequence"))
        order.write(
            {
                "order_line": [
                    Command.create(
                        {
                            "product_id": free.id,
                            "name": "Montaje y desmontaje",
                            "product_uom_qty": 1,
                            "sequence": last + 1,
                        }
                    )
                ]
            }
        )
        rows = self._rows(order.picking_ids)
        self.assertEqual(rows[-2], "Mesa redonda")
        self.assertTrue(rows[-1].startswith("Montaje y desmontaje ("))

    def test_delivery_is_not_affected(self):
        order = self._confirmed()
        picking = order.picking_ids
        picking.action_assign()
        picking.move_ids.filtered("product_id").picked = True
        self.assertIs(picking.button_validate(), True)
        self.assertEqual(picking.state, "done")
        self.assertEqual(
            order.order_line.filtered(lambda l: l.product_id.is_storable).mapped("qty_delivered"),
            [5, 3],
        )

    # Descriptions of the order lines (18.0.1.0.3) ---------------------------

    def _described_order(self):
        order = self._order(
            [
                (SECTION, "Campaña de Navidad\nDía 11 de diciembre\nPlaza América"),
                (self.chair, 2),
                (self.table, 1),
            ]
        )
        chair_line = order.order_line.filtered(lambda line: line.product_id == self.chair)
        chair_line.name = f"{chair_line.name}\nPantalla y mando"
        order.action_confirm()
        return order, chair_line

    @staticmethod
    def _move_of(order, product):
        return order.picking_ids.move_ids.filtered(lambda move: move.product_id == product)

    def test_line_description_reaches_the_delivery(self):
        order, _chair_line = self._described_order()
        chairs = self._move_of(order, self.chair)
        self.assertEqual(chairs.description_picking, "Silla plegable\nPantalla y mando")
        # The delivery slip prints it below the product.
        self.assertEqual(chairs._get_report_description_picking(), "Pantalla y mando")
        # A line without text of its own stays as Odoo writes it.
        self.assertEqual(self._move_of(order, self.table).description_picking, "Mesa redonda")

    def test_section_keeps_its_lines(self):
        order, _chair_line = self._described_order()
        section = order.picking_ids.move_ids.filtered(
            lambda move: move.display_type == SECTION
        )
        self.assertEqual(section.name, "Campaña de Navidad\nDía 11 de diciembre\nPlaza América")

    def test_line_description_change_follows(self):
        order, chair_line = self._described_order()
        chairs = self._move_of(order, self.chair)
        chair_line.name = "Silla plegable\nCon funda"
        self.assertEqual(chairs.description_picking, "Silla plegable\nCon funda")
        chair_line.name = "Silla plegable"
        self.assertEqual(chairs.description_picking, "Silla plegable")

    def test_rewritten_line_keeps_the_whole_text(self):
        order = self._order([(self.chair, 20)])
        order.order_line.name = "Sillas del escenario\nDe la nave 2"
        order.action_confirm()
        self.assertEqual(
            self._move_of(order, self.chair).description_picking,
            "Silla plegable\nSillas del escenario\nDe la nave 2",
        )

    def test_more_quantity_keeps_one_move(self):
        order, chair_line = self._described_order()
        chair_line.product_uom_qty = 4
        chairs = self._move_of(order, self.chair)
        self.assertEqual(len(chairs), 1)
        self.assertEqual(chairs.product_uom_qty, 4)

    def test_description_after_delivery_is_kept(self):
        order, chair_line = self._described_order()
        picking = order.picking_ids
        picking.action_assign()
        picking.move_ids.filtered("product_id").picked = True
        picking.button_validate()
        chair_line.name = "Silla plegable\nOtro texto"
        self.assertEqual(
            self._move_of(order, self.chair).description_picking,
            "Silla plegable\nPantalla y mando",
        )
