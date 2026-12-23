# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.tests import tagged

from .common import NfcCase


@tagged("post_install", "-at_install")
class TestNfcTag(NfcCase):
    def test_register_a_written_tag(self):
        self.assertEqual(self.castle.nfc_tag_summary, "None written from Odoo yet")
        result = self.castle.nfc_register_tag("04:aa:bb:cc", "NFCT-HIN-001", "CASTILLO")
        tag = self.castle.nfc_tag_ids
        self.assertEqual(
            (tag.serial, tag.text, tag.previous_text),
            ("04:AA:BB:CC", "NFCT-HIN-001", "CASTILLO"),
        )
        self.assertIn("reads “NFCT-HIN-001”", result["summary"])
        self.assertEqual(self.castle.nfc_tag_summary, result["summary"])
        self.assertEqual(self.castle.product_tmpl_id.nfc_tag_summary, result["summary"])

        self.castle.nfc_register_tag("04:AA:BB:DD", "NFCT-HIN-001")
        self.assertTrue(self.castle.nfc_tag_summary.startswith("2 tags"))

    def test_a_rewritten_tag_changes_product(self):
        self.castle.nfc_register_tag("04AABBEE", "NFCT-HIN-001")
        self.slide.nfc_register_tag("04:AA:BB:EE", "NFCT-TOB-002", "NFCT-HIN-001")
        tags = self.env["product.nfc.tag"].search([("serial", "=", "04:AA:BB:EE")])
        self.assertEqual(len(tags), 1)
        self.assertEqual((tags.product_id, tags.text), (self.slide, "NFCT-TOB-002"))
        self.assertFalse(self.castle.nfc_tag_ids)

    def test_without_serial_nothing_is_stored(self):
        result = self.castle.nfc_register_tag("", "NFCT-HIN-001")
        self.assertFalse(self.castle.nfc_tag_ids)
        self.assertEqual(result["summary"], "None written from Odoo yet")

    def test_tag_still_found_after_the_reference_changes(self):
        self.castle.nfc_register_tag("04:CC:DD:01", "NFCT-HIN-001")
        self.castle.default_code = "NFCT-HIN-100"
        picking = self._picking([(self.castle, 1)], origin="S00020")
        result = picking.nfc_scan("NFCT-HIN-001", "04ccdd01")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["product_id"], self.castle.id)
        self.assertEqual(
            picking.nfc_scan("NFCT-HIN-001")["code"], "unknown", "No serial"
        )

    def test_register_returns_chip_and_count(self):
        first = self.castle.nfc_register_tag("04:aa:00:01", "NFCT-HIN-001")
        self.assertEqual((first["serial"], first["count"]), ("04:AA:00:01", 1))
        second = self.castle.nfc_register_tag("04:aa:00:02", "NFCT-HIN-001")
        self.assertEqual(second["count"], 2)
        self.assertEqual(self.castle.nfc_tag_count, 2)
        self.assertEqual(self.castle.product_tmpl_id.nfc_tag_count, 2)
        action = self.castle.product_tmpl_id.action_nfc_tags()
        self.assertEqual(action["res_model"], "product.nfc.tag")
        self.assertEqual(
            self.env["product.nfc.tag"].search(action["domain"]),
            self.castle.nfc_tag_ids,
        )

    def test_retired_tag_no_longer_counts(self):
        self.castle.nfc_register_tag("04:EE:00:01", "NFCT-HIN-001")
        self.castle.nfc_register_tag("04:EE:00:02", "NFCT-HIN-001")
        broken = self.castle.nfc_tag_ids.filtered(lambda t: t.serial == "04:EE:00:01")
        broken.action_nfc_retire()
        self.assertFalse(broken.active)
        self.assertTrue(broken.retired_on)
        self.assertEqual(broken.retired_by_id, self.env.user)
        self.assertEqual(self.castle.nfc_tag_count, 1)
        self.assertNotIn("2 tags", self.castle.nfc_tag_summary)

        picking = self._picking([(self.castle, 2)], origin="S00030")
        result = picking.nfc_scan("NFCT-HIN-001", "04ee0001")
        self.assertEqual((result["status"], result["code"]), ("error", "retired"))
        self.assertEqual(picking.nfc_scan_count, 0)
        self.assertEqual(picking.nfc_scan("NFCT-HIN-001", "04ee0002")["status"], "ok")

        broken.action_nfc_restore()
        self.assertTrue(broken.active)
        self.assertFalse(broken.retired_on)
        self.assertEqual(picking.nfc_scan("NFCT-HIN-001", "04ee0001")["status"], "ok")

    def test_writing_a_retired_tag_brings_it_back(self):
        self.castle.nfc_register_tag("04:EE:00:03", "NFCT-HIN-001")
        self.castle.nfc_tag_ids.action_nfc_retire()
        self.assertFalse(self.castle.nfc_tag_ids)
        self.slide.nfc_register_tag("04:EE:00:03", "NFCT-TOB-002")
        tag = self.env["product.nfc.tag"].search([("serial", "=", "04:EE:00:03")])
        self.assertEqual((tag.product_id, tag.active), (self.slide, True))
        self.assertFalse(tag.retired_on)

    def test_write_info(self):
        info = self.castle.nfc_write_info()
        self.assertEqual(
            (info["product_id"], info["code"], info["problem"]),
            (self.castle.id, "NFCT-HIN-001", ""),
        )
        self.assertEqual(self.castle.product_tmpl_id.nfc_write_info(), info)

        no_code = self._product("NFC test no reference", False)
        self.assertEqual(no_code.nfc_write_info()["problem"], "no_code")
        service = self._product(
            "NFC test transport", "NFCT-SRV-301", type="service", is_storable=False
        )
        self.assertEqual(service.nfc_write_info()["problem"], "not_goods")

        colour = self.env["product.attribute"].create(
            {
                "name": "NFC test colour",
                "value_ids": [
                    Command.create({"name": "Red"}),
                    Command.create({"name": "Blue"}),
                ],
            }
        )
        balloons = self.env["product.template"].create(
            {
                "name": "NFC test balloons",
                "type": "consu",
                "attribute_line_ids": [
                    Command.create(
                        {
                            "attribute_id": colour.id,
                            "value_ids": [Command.set(colour.value_ids.ids)],
                        }
                    )
                ],
            }
        )
        self.assertEqual(balloons.product_variant_count, 2)
        self.assertEqual(balloons.nfc_write_info()["problem"], "variants")
        self.assertFalse(balloons.nfc_tag_summary)
