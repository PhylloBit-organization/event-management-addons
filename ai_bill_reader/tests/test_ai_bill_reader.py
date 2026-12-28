"""The reader in Odoo, with a fake engine: no request leaves the server."""

import copy
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .. import lib as reader
from .common import IBAN, INVOICE, AiBillReaderCase, FakeEngine


@tagged("post_install", "-at_install")
class TestAiBillReader(AiBillReaderCase):
    # reading -----------------------------------------------------------------

    def test_upload_reads_and_fills_the_bill(self):
        move, engine = self.upload(self.invoice())
        self.assertEqual(move.ai_reader_state, "verified", move.ai_reader_data)
        self.assertEqual(move.ref, "FV-0042")
        self.assertEqual(str(move.invoice_date), "2026-07-31")
        self.assertEqual(str(move.invoice_date_due), "2026-08-30")
        partner = move.partner_id
        self.assertEqual(partner.name, "Hardware Example Ltd")
        self.assertEqual(partner.vat, "ESA12345674")
        self.assertEqual(partner.country_id, self.env.ref("base.es"))
        self.assertEqual(move.partner_bank_id.sanitized_acc_number, IBAN)
        self.assertFalse(move.partner_bank_id.allow_out_payment)
        lines = move.invoice_line_ids
        self.assertEqual(lines.mapped("name"), ["[T440] Screw 4x40", "Cement 25 kg"])
        self.assertEqual(lines.mapped("quantity"), [100, 10])
        self.assertEqual(lines[1].discount, 10)
        self.assertEqual(lines.tax_ids, self.tax_21)
        self.assertAlmostEqual(move.amount_total, 74.42)
        self.assertEqual(set(self.keys(move)), {"partner_created", "bank_new"})
        # The buyer is sent so that it is never taken for the supplier.
        self.assertEqual(engine.requests[0]["company"]["vat"], "ESB12345674")
        usage = self.env["ai.bill.reader.usage"].search([("move_id", "=", move.id)])
        self.assertEqual(len(usage), 1)
        self.assertEqual(usage.result, "verified")
        self.assertGreater(usage.cost, 0)
        self.assertTrue(
            any("Read with AI" in (msg.body or "") for msg in move.message_ids)
        )

    def test_existing_supplier_by_tax_id(self):
        supplier = self.env["res.partner"].create(
            {"name": "Hardware Example", "vat": "ESA12345674", "is_company": True}
        )
        move, _engine = self.upload(self.invoice())
        self.assertEqual(move.partner_id, supplier)
        self.assertNotIn("partner_created", self.keys(move))

    def test_second_reading_fixes_the_numbers(self):
        wrong = self.invoice(untaxed_amount=71.5)
        second = FakeEngine(self.invoice())
        move, _engine = self.upload(wrong, second=second)
        self.assertEqual(move.ai_reader_state, "verified")
        self.assertIn("second_pass", self.keys(move))
        self.assertIn('"untaxed_amount": 71.5', second.requests[0]["previous"])
        self.assertEqual(
            self.env["ai.bill.reader.usage"].search_count([("move_id", "=", move.id)]),
            2,
        )

    def test_lines_that_do_not_add_up_give_one_line_per_rate(self):
        data = self.invoice()
        data["lines"][1]["amount"] = 59.5
        move, _engine = self.upload(data)
        self.assertEqual(move.ai_reader_state, "review")
        self.assertEqual(move.ai_reader_data["line_mode"], "summary")
        self.assertEqual(len(move.invoice_line_ids), 1)
        self.assertAlmostEqual(move.amount_total, 74.42)
        self.assertIn("lines_sum", self.keys(move))

    def test_switch_line_mode_and_remember_it(self):
        move, _engine = self.upload(self.invoice())
        move.action_ai_reader_summary()
        self.assertEqual(len(move.invoice_line_ids), 1)
        self.assertEqual(move.ai_reader_data["line_mode"], "summary")
        self.assertAlmostEqual(move.amount_total, 74.42)
        move.action_ai_reader_detail()
        self.assertEqual(len(move.invoice_line_ids), 2)
        move.action_ai_reader_summary()
        move.action_post()
        self.assertEqual(move.partner_id.ai_reader_line_mode, "summary")
        # The next bill of the supplier comes with one line per rate.
        next_move, _engine = self.upload(self.invoice(invoice_number="FV-0043"))
        self.assertEqual(len(next_move.invoice_line_ids), 1)

    def test_credit_note(self):
        bill, _engine = self.upload(self.invoice())
        bill.action_post()
        refund, _engine = self.upload(
            self.invoice(
                document_type="credit_note",
                invoice_number="AB-1",
                refunded_invoice_number="FV-0042",
            )
        )
        self.assertEqual(refund.move_type, "in_refund")
        self.assertEqual(refund.reversed_entry_id, bill)
        self.assertAlmostEqual(refund.amount_total, 74.42)
        self.assertEqual(refund.ai_reader_state, "verified")

    def test_own_invoice_and_documents_that_are_not_invoices(self):
        data = self.invoice()
        data["supplier"]["vat"] = "B12345674"
        move, _engine = self.upload(data)
        self.assertEqual(move.ai_reader_state, "own_invoice")
        self.assertFalse(move.invoice_line_ids)
        self.assertFalse(move.partner_id)
        move, _engine = self.upload(self.invoice(document_type="delivery_note"))
        self.assertEqual(move.ai_reader_state, "not_invoice")
        self.assertFalse(move.invoice_line_ids)

    def test_withholding(self):
        data = self.invoice(total_amount=65.19)
        data["taxes"].append(
            {"kind": "withholding", "rate": 15, "base": 61.5, "amount": 9.23}
        )
        move, _engine = self.upload(data)
        self.assertEqual(
            move.invoice_line_ids[0].tax_ids, self.tax_21 | self.withholding_15
        )
        self.assertAlmostEqual(move.amount_total, 65.19)
        self.assertEqual(move.ai_reader_state, "verified", move.ai_reader_data)

    def test_tax_rounding_is_set_to_the_invoice(self):
        self.company.tax_calculation_rounding_method = "round_per_line"
        line = copy.deepcopy(INVOICE["lines"][1])
        line.update(quantity=1, unit_price=0.25, discount_percent=0, amount=0.25)
        data = self.invoice(
            lines=[line, dict(line)],
            taxes=[{"kind": "vat", "rate": 21, "base": 0.5, "amount": 0.11}],
            untaxed_amount=0.5,
            total_amount=0.61,
        )
        move, _engine = self.upload(data)
        self.assertAlmostEqual(move.amount_tax, 0.11)
        self.assertAlmostEqual(move.amount_total, 0.61)
        self.assertIn("vat_adjusted", self.keys(move))
        self.assertEqual(move.ai_reader_state, "verified")

    def test_iban_that_is_not_the_suppliers(self):
        supplier = self.env["res.partner"].create(
            {"name": "Hardware Example", "vat": "ESA12345674", "is_company": True}
        )
        known = self.env["res.partner.bank"].create(
            {"partner_id": supplier.id, "acc_number": "ES7620770024003102575766"}
        )
        move, _engine = self.upload(self.invoice())
        self.assertIn("bank_other", self.keys(move))
        self.assertEqual(move.ai_reader_state, "review")
        self.assertEqual(supplier.bank_ids, known)

    def test_missing_tax_and_duplicate(self):
        first, _engine = self.upload(self.invoice())
        first.action_post()
        data = self.invoice()
        for line in data["lines"]:
            line["tax_rates"] = [7]
        data["taxes"] = [{"kind": "vat", "rate": 7, "base": 61.5, "amount": 4.31}]
        data["total_amount"] = 65.81
        move, _engine = self.upload(data)
        keys = self.keys(move)
        self.assertIn("tax_missing", keys)
        self.assertIn("duplicate", keys)
        self.assertEqual(move.ai_reader_state, "review")

    def test_supplier_not_created_when_disabled(self):
        self.company.ai_reader_create_partner = False
        move, _engine = self.upload(self.invoice())
        self.assertFalse(move.partner_id)
        self.assertIn("partner_missing", self.keys(move))

    def test_hints_of_the_supplier_are_sent(self):
        supplier = self.env["res.partner"].create(
            {"name": "Hardware Example", "ai_reader_hints": "Number after «Doc»."}
        )
        move = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": supplier.id}
        )
        attachment = self.attachment()
        attachment.write({"res_model": "account.move", "res_id": move.id})
        engine, patcher = self.engines(self.invoice())
        with patcher:
            move.action_ai_reader_read()
        self.assertEqual(engine.requests[0]["hints"], "Number after «Doc».")

    # errors and queue ---------------------------------------------------------

    def test_errors_are_on_the_bill(self):
        move, _engine = self.upload(reader.ReaderError("auth"))
        self.assertEqual(move.ai_reader_state, "error")
        self.assertIn("API key", move.ai_reader_note)
        self.assertFalse(move.invoice_line_ids)

    def test_temporary_error_is_read_again_later(self):
        move, _engine = self.upload(reader.ReaderError("server", retryable=True))
        self.assertEqual(move.ai_reader_state, "queued")
        self.assertEqual(move.ai_reader_attempts, 1)
        self.assertTrue(move.ai_reader_next_try)
        move.ai_reader_next_try = fields.Datetime.now() - timedelta(minutes=1)
        _first, patcher = self.engines(self.invoice())
        with patcher:
            self.env["account.move"]._cron_ai_reader_process()
        self.assertEqual(move.ai_reader_state, "verified")
        self.assertEqual(move.ai_reader_attempts, 0)

    def test_several_pdfs_are_read_in_the_background(self):
        moves, engine = self.upload(files=2)
        self.assertEqual(moves.mapped("ai_reader_state"), ["queued", "queued"])
        self.assertFalse(engine.requests)
        # Who uploaded them is told when they are read.
        moves.ai_reader_user_id = self.env.ref("base.user_admin")
        _first, patcher = self.engines(
            self.invoice(), self.invoice(invoice_number="FV-0043")
        )
        with patcher:
            self.env["account.move"]._cron_ai_reader_process()
            self.assertEqual(moves.mapped("ai_reader_state"), ["verified", "queued"])
            self.env["account.move"]._cron_ai_reader_process()
        self.assertEqual(sorted(moves.mapped("ref")), ["FV-0042", "FV-0043"])
        self.assertEqual(set(moves.mapped("ai_reader_state")), {"verified"})

    def test_queued_bill_with_lines_is_not_touched(self):
        moves, _engine = self.upload(files=2)
        move = moves[0]
        move.invoice_line_ids = [
            fields.Command.create({"name": "By hand", "quantity": 1, "price_unit": 5})
        ]
        _first, patcher = self.engines(self.invoice())
        with patcher:
            self.env["account.move"]._cron_ai_reader_process(limit=1)
        self.assertEqual(move.invoice_line_ids.name, "By hand")
        self.assertFalse(move.ai_reader_state)

    def test_monthly_limit(self):
        self.company.ai_reader_monthly_limit = 1
        self.upload(self.invoice())
        move, engine = self.upload(self.invoice(invoice_number="FV-0043"))
        self.assertEqual(move.ai_reader_state, "error")
        self.assertIn("monthly limit", move.ai_reader_note)
        self.assertFalse(engine.requests)

    def test_no_key_no_reading(self):
        self.env["ir.config_parameter"].sudo().set_param("ai_bill_reader.api_key", "")
        move, engine = self.upload(self.invoice())
        self.assertFalse(move.ai_reader_state)
        self.assertFalse(engine.requests)

    def test_read_button_needs_a_draft_vendor_bill_with_pdf(self):
        move = self.env["account.move"].create({"move_type": "in_invoice"})
        self.assertFalse(move.ai_reader_can_read)
        with self.assertRaises(UserError):
            move.action_ai_reader_read()

    def test_settings_test_key(self):
        settings = self.env["res.config.settings"].create(
            {"ai_reader_api_key": "sk-ant-test"}
        )
        with patch.object(reader.ClaudeEngine, "check", return_value=True):
            action = settings.action_ai_reader_test()
        self.assertEqual(action["params"]["type"], "success")
