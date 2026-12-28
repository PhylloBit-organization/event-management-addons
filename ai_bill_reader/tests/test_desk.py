"""The «Bill reader» screen."""

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AiBillReaderCase


@tagged("post_install", "-at_install")
class TestBillReaderDesk(AiBillReaderCase):
    def setUp(self):
        super().setUp()
        # The library of the AI may be missing where the tests run.
        patcher = patch(
            "odoo.addons.ai_bill_reader.models.account_move_desk.find_spec",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.Move = self.env["account.move"]

    def receive(self, *answers, files=1):
        ids = [self.attachment(f"desk{number}.pdf").id for number in range(files)]
        result = self.Move.ai_reader_desk_receive(ids)
        _engine, patcher = self.engines(*answers)
        with patcher:
            for _answer in answers:
                self.Move._cron_ai_reader_process()
        return self.Move.browse(result["ids"])

    def test_receive_and_check_a_bill(self):
        move = self.receive(self.invoice())
        self.assertEqual(move.ai_reader_state, "verified", move.ai_reader_data)
        self.assertEqual(move.state, "draft")
        bill = move.ai_reader_desk_bill()
        self.assertEqual(bill["tone"], "verified")
        self.assertEqual(bill["number"], "FV-0042")
        self.assertEqual(bill["pdf"], move.ai_reader_attachment_id.id)
        self.assertEqual(len(bill["lines"]), 2)
        self.assertEqual(bill["total"], bill["pdf_total"])
        self.assertTrue(bill["can_switch"])
        self.assertEqual(len(move.ai_reader_desk_switch("summary")["lines"]), 1)
        self.assertEqual(len(move.ai_reader_desk_switch("detail")["lines"]), 2)

    def test_reads_although_the_automatic_reading_is_off(self):
        self.company.ai_reader_auto = False
        move = self.receive()
        self.assertEqual(move.ai_reader_state, "queued")

    def test_figures_and_filters(self):
        good, wrong = (
            self.receive(self.invoice()),
            self.receive(self.invoice(invoice_number="FV-0043", total_amount=99)),
        )
        self.assertEqual(wrong.ai_reader_state, "review")
        ids = [bill["id"] for bill in self.Move.ai_reader_desk("review")["bills"]]
        self.assertIn(wrong.id, ids)
        self.assertNotIn(good.id, ids)
        data = self.Move.ai_reader_desk(search="FV-0043")
        self.assertEqual([bill["id"] for bill in data["bills"]], wrong.ids)
        before = data["figures"]["posted"]
        good.action_post()
        self.assertEqual(self.Move.ai_reader_desk()["figures"]["posted"], before + 1)

    def test_only_own_loose_pdfs(self):
        used = self.attachment()
        used.write({"res_model": "res.partner", "res_id": self.company.partner_id.id})
        with self.assertRaises(UserError):
            self.Move.ai_reader_desk_receive(used.ids)

    def test_without_key(self):
        self.env["ir.config_parameter"].sudo().set_param("ai_bill_reader.api_key", "")
        self.assertTrue(self.Move.ai_reader_desk()["problem"])
        with self.assertRaises(UserError):
            self.Move.ai_reader_desk_receive(self.attachment().ids)
