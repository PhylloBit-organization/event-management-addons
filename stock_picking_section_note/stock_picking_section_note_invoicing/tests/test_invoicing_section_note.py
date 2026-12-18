# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import Form, tagged

from odoo.addons.stock_picking_invoicing.tests.common import (
    TestStockPickingInvoicingCommon,
)
from odoo.addons.stock_picking_section_note.tests.common import (
    NOTE,
    SECTION,
    SectionNoteCommon,
)


@tagged("post_install", "-at_install")
class TestInvoicingSectionNote(SectionNoteCommon):
    def test_display_rows_are_never_to_be_invoiced(self):
        picking = self._picking(
            [(SECTION, "Zona infantil"), (self.chair, 2), (NOTE, "Frágil")]
        )
        picking.set_to_be_invoiced()
        display = picking.move_ids.filtered("display_type")
        self.assertEqual(set(display.mapped("invoice_state")), {"none"})
        self.assertEqual(
            picking.move_ids.filtered("product_id").invoice_state, "2binvoiced"
        )


@tagged("post_install", "-at_install")
class TestInvoiceFromPickingWithSections(TestStockPickingInvoicingCommon):
    def _picking_with_sections(self):
        picking = self.picking_out_2
        Move = self.env["stock.move"]
        Move.create(
            [
                picking._prepare_display_move_vals(NOTE, "Entregar antes de las 9:00", 1),
                picking._prepare_display_move_vals(SECTION, "Zona infantil", 2),
            ]
        )
        picking.set_to_be_invoiced()
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids.filtered("product_id"):
            move.quantity = move.product_uom_qty
            move.picked = True
        self.assertIs(picking.button_validate(), True)
        return picking

    def _invoice(self, picking, group):
        with Form(
            self.env["stock.invoice.onshipping"].with_context(
                active_ids=picking.ids, active_model=picking._name
            )
        ) as wizard_form:
            wizard_form.group = group
            wizard = wizard_form.save()
        wizard.action_generate()
        return picking.invoice_ids

    def _assert_invoiced(self, picking, invoice):
        self.assertEqual(len(invoice), 1)
        self.assertEqual(picking.invoice_state, "invoiced")
        lines = invoice.invoice_line_ids
        self.assertEqual(set(lines.mapped("display_type")), {"product"})
        self.assertEqual(
            lines.product_id, picking.move_ids.filtered("product_id").product_id
        )
        self.assertTrue(all(lines.mapped("price_unit")))
        self.assertFalse(picking.move_ids.filtered("display_type").invoice_line_ids)

    def test_invoice_grouped_by_partner_and_product(self):
        """Grouping by partner prices every move first: a section raised
        "Expected singleton: product.product()"."""
        picking = self._picking_with_sections()
        self._assert_invoiced(picking, self._invoice(picking, "partner_product"))

    def test_invoice_grouped_by_partner(self):
        picking = self._picking_with_sections()
        self._assert_invoiced(picking, self._invoice(picking, "partner"))

    def test_invoice_one_per_picking(self):
        picking = self._picking_with_sections()
        self._assert_invoiced(picking, self._invoice(picking, "picking"))

    def test_section_forced_to_be_invoiced_is_skipped(self):
        picking = self._picking_with_sections()
        # An import or a direct write bypasses _update_invoice_state.
        picking.move_ids.filtered("display_type").write({"invoice_state": "2binvoiced"})
        self._assert_invoiced(picking, self._invoice(picking, "picking"))
