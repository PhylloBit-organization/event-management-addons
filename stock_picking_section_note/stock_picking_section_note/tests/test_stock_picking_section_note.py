# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import NOTE, SECTION, SectionNoteCommon


@tagged("post_install", "-at_install")
class TestStockPickingSectionNote(SectionNoteCommon):
    def _delivery(self):
        return self._picking(
            [
                (NOTE, "Entregar antes de las 9:00"),
                (SECTION, "Zona infantil"),
                (self.chair, 5),
                (NOTE, "Montar junto al escenario"),
                (SECTION, "Zona comedor"),
                (self.table, 3),
            ]
        )

    # Neutral for stock -----------------------------------------------------

    def test_display_rows_are_neutral(self):
        picking = self._delivery()
        display = self._display(picking)
        self.assertEqual(len(display), 4)
        for move in display:
            self.assertEqual(move.state, "cancel")
            self.assertFalse(move.product_id)
            self.assertEqual(move.product_uom_qty, 0)
            self.assertEqual(move.product_uom, self.unit)

        picking.action_confirm()
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        self.assertFalse(display.move_line_ids)

        picking.move_ids.filtered("product_id").picked = True
        self.assertIs(picking.button_validate(), True)
        self.assertEqual(picking.state, "done")
        self.assertEqual(set(display.mapped("state")), {"cancel"})
        self.assertEqual(
            sum(picking.move_ids.filtered("product_id").mapped("quantity")), 8
        )

    def test_only_sections_stay_draft(self):
        picking = self._picking([(SECTION, "Zona infantil"), (NOTE, "Sin productos aún")])
        self.assertEqual(picking.state, "draft")

    def test_cancelled_products_still_cancel_the_transfer(self):
        picking = self._delivery()
        picking.action_confirm()
        picking.action_cancel()
        self.assertEqual(picking.state, "cancel")

    def test_done_transfer_accepts_a_new_note(self):
        picking = self._delivery()
        picking.action_confirm()
        picking.action_assign()
        picking.move_ids.filtered("product_id").picked = True
        picking.button_validate()
        note = self.env["stock.move"].create(
            picking._prepare_display_move_vals(NOTE, "Recogido por el cliente")
        )
        self.assertEqual(note.state, "cancel")
        self.assertEqual(picking.state, "done")

    def test_display_rows_added_to_a_confirmed_transfer_are_not_additional(self):
        picking = self._delivery()
        picking.action_confirm()
        note = self.env["stock.move"].create(
            picking._prepare_display_move_vals(NOTE, "Llamar al llegar")
        )
        self.assertEqual(note.state, "cancel")
        self.assertFalse(note.additional)
        self.assertFalse(note.picked)

    def test_transfer_with_only_display_rows_can_be_cancelled(self):
        picking = self._picking([(SECTION, "Zona infantil"), (NOTE, "Sin productos aún")])
        picking.action_cancel()
        self.assertEqual(picking.state, "cancel")

    # Availability (production error) -------------------------------------------

    def _rows(self):
        return [
            (NOTE, "Entregar antes de las 9:00"),
            (SECTION, "Zona infantil"),
            (self.chair, 5),
            (NOTE, "Montar junto al escenario"),
            (SECTION, "Zona comedor"),
            (self.table, 3),
        ]

    def test_availability_with_display_rows(self):
        """Opening a confirmed delivery read products_availability, which raised
        "precision_rounding must be positive, got 0.0"."""
        picking = self._picking(self._rows())
        twin = self._without_display_rows(self._rows())
        for step in ("action_confirm", "action_assign"):
            getattr(picking, step)()
            getattr(twin, step)()
            self._assert_same_availability(picking, twin)
        self.assertEqual(picking.products_availability_state, "available")

    def test_availability_not_available_with_display_rows(self):
        lamp = self.env["product.product"].create({"name": "Farol", "is_storable": True})
        rows = [(SECTION, "Iluminación"), (lamp, 4), (NOTE, "Frágil")]
        picking = self._picking(rows)
        twin = self._without_display_rows(rows)
        (picking | twin).action_confirm()
        self._assert_same_availability(picking, twin)
        self.assertEqual(picking.products_availability_state, "late")

    def test_availability_after_editing_a_section(self):
        picking = self._picking(self._rows())
        picking.action_confirm()
        self._display(picking)[1].name = "Zona infantil (patio)"
        self.assertEqual(self._availability(picking)["products_availability_state"], "available")

    def test_check_availability_button_ignores_display_rows(self):
        lamp = self.env["product.product"].create({"name": "Farol", "is_storable": True})
        rows = [(SECTION, "Iluminación"), (lamp, 4)]
        picking = self._picking(rows)
        twin = self._without_display_rows(rows)
        (picking | twin).action_confirm()
        (picking | twin).move_ids.filtered("product_id").picked = True
        self._assert_same_availability(picking, twin)
        self.assertFalse(picking.show_check_availability)

    def test_untracked_transfer_is_not_tracked(self):
        picking = self._picking(self._rows())
        self.assertFalse(picking.has_tracking)

    # Backorders --------------------------------------------------------------

    def test_backorder_gets_the_sections_of_its_products(self):
        picking = self._delivery()
        picking.action_confirm()
        picking.action_assign()
        chair_move = picking.move_ids.filtered(lambda m: m.product_id == self.chair)
        table_move = picking.move_ids.filtered(lambda m: m.product_id == self.table)
        chair_move.picked = True
        table_move.quantity = 0
        action = picking.button_validate()
        wizard = Form(
            self.env[action["res_model"]].with_context(action["context"])
        ).save()
        wizard.process()

        backorder = picking.backorder_ids
        self.assertEqual(len(backorder), 1)
        self.assertEqual(
            self._texts(backorder.move_ids.sorted(lambda m: (m.sequence, m.id))),
            ["Entregar antes de las 9:00", "Zona comedor", "Mesa redonda"],
        )
        self.assertEqual(set(self._display(backorder).mapped("state")), {"cancel"})
        # The original keeps its rows for what it delivered.
        self.assertEqual(len(self._display(picking)), 4)
        # The backorder opens without error too.
        self.assertEqual(self._availability(backorder)["products_availability_state"], "available")

    def test_split_keeps_the_display_rows_of_the_original(self):
        """«Dividir» passed the sections to the new transfer: the original lost them."""
        picking = self._delivery()
        picking.action_confirm()
        picking.action_assign()
        picking.move_ids.filtered(lambda m: m.product_id == self.table).quantity = 0
        picking.action_split_transfer()

        new = picking.backorder_ids
        self.assertEqual(len(new), 1)
        self.assertEqual(
            self._texts(picking.move_ids.sorted(lambda m: (m.sequence, m.id))),
            [
                "Entregar antes de las 9:00",
                "Zona infantil",
                "Silla plegable",
                "Montar junto al escenario",
                "Zona comedor",
            ],
        )
        self.assertEqual(
            self._texts(new.move_ids.sorted(lambda m: (m.sequence, m.id))),
            ["Entregar antes de las 9:00", "Zona comedor", "Mesa redonda"],
        )
        self.assertEqual(set(self._display(new).mapped("state")), {"cancel"})

    # Returns -------------------------------------------------------------------

    def test_return_ignores_display_rows(self):
        picking = self._delivery()
        picking.action_confirm()
        picking.action_assign()
        picking.move_ids.filtered("product_id").picked = True
        picking.button_validate()

        wizard = Form(
            self.env["stock.return.picking"].with_context(
                active_id=picking.id, active_model="stock.picking"
            )
        ).save()
        self.assertEqual(
            wizard.product_return_moves.move_id, picking.move_ids.filtered("product_id")
        )
        wizard.product_return_moves.filtered(
            lambda line: line.product_id == self.chair
        ).quantity = 2
        returned = self.env["stock.picking"].browse(wizard.action_create_returns()["res_id"])
        self.assertFalse(returned.move_ids.filtered("display_type"))
        self.assertEqual(returned.move_ids.product_id, self.chair)
        returned.move_ids.picked = True
        returned.button_validate()
        self.assertEqual(returned.state, "done")
        self.assertEqual(picking.state, "done")

    # Rules ---------------------------------------------------------------------

    def test_display_rows_never_take_a_product(self):
        picking = self._delivery()
        section = self._display(picking)[1]
        with self.assertRaises(UserError):
            section.product_id = self.chair
        vals = picking._prepare_display_move_vals(SECTION, "Con producto")
        vals["product_id"] = self.chair.id
        with self.assertRaises(UserError):
            self.env["stock.move"].create(vals)

    def test_stock_values_are_ignored_on_display_rows(self):
        section = self._display(self._delivery())[1]
        section.write({"state": "assigned", "product_uom_qty": 4, "name": "Zona VIP"})
        self.assertEqual(section.state, "cancel")
        self.assertEqual(section.product_uom_qty, 0)
        self.assertEqual(section.name, "Zona VIP")

    def test_copy_keeps_display_rows_cancelled(self):
        copy = self._delivery().copy()
        self.assertEqual(len(self._display(copy)), 4)
        self.assertEqual(set(self._display(copy).mapped("state")), {"cancel"})
        self.assertEqual(copy.state, "draft")

    def test_onchanges_leave_display_rows_alone(self):
        move = self.env["stock.move"].new(
            {"display_type": SECTION, "name": "Zona infantil", "picking_type_id": self.picking_type_out.id}
        )
        self.assertEqual(move.product_uom, self.unit)
        self.assertIsNone(move._onchange_product_uom())
        move._onchange_product_id()
        self.assertEqual(move.name, "Zona infantil")

    # Delivery slip ---------------------------------------------------------------

    def _slip(self, picking):
        return self.env["ir.actions.report"]._render_qweb_html(
            "stock.report_deliveryslip", picking.ids
        )[0].decode()

    def _assert_in_order(self, html, texts):
        positions = [html.find(text) for text in texts]
        self.assertNotIn(-1, positions, texts)
        self.assertEqual(positions, sorted(positions), texts)

    def test_slip_pending_transfer(self):
        picking = self._delivery()
        picking.action_confirm()
        self._assert_in_order(
            self._slip(picking),
            [
                "Entregar antes de las 9:00",
                "Zona infantil",
                "Silla plegable",
                "Montar junto al escenario",
                "Zona comedor",
                "Mesa redonda",
            ],
        )

    def test_slip_done_transfer(self):
        picking = self._delivery()
        picking.action_confirm()
        picking.action_assign()
        picking.move_ids.filtered("product_id").picked = True
        picking.button_validate()
        html = self._slip(picking)
        self.assertIn('name="stock_move_line_section_table"', html)
        self._assert_in_order(
            html, ["Zona infantil", "Silla plegable", "Zona comedor", "Mesa redonda"]
        )

    def test_slip_skips_sections_without_products(self):
        picking = self._picking(
            [(SECTION, "Zona vacía"), (SECTION, "Zona comedor"), (self.table, 3)]
        )
        picking.action_confirm()
        self.assertEqual(
            self._texts(picking._get_delivery_slip_rows()), ["Zona comedor", "Mesa redonda"]
        )

    def test_slip_without_sections_is_unchanged(self):
        picking = self._picking([(self.chair, 2), (self.table, 1)])
        picking.action_confirm()
        self.assertEqual(
            picking._get_delivery_slip_rows(), picking.move_ids.filtered("product_uom_qty")
        )
        self.assertNotIn("o_line_note", self._slip(picking))
