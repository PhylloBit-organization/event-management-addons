# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import tagged

from .common import NfcCase


@tagged("post_install", "-at_install")
class TestNfcScan(NfcCase):
    # Finding the product ------------------------------------------------

    def test_find_by_reference(self):
        picking = self._picking()
        for text in ("NFCT-HIN-001", "nfct-hin-001", "[NFCT-HIN-001] Anything"):
            product, problem = picking._nfc_find_product(text, "")
            self.assertEqual((product, problem), (self.castle, ""), text)

    def test_find_by_name_without_case_or_accents(self):
        picking = self._picking()
        for text in (
            "NFC TEST TOBOGAN ACUATICO",
            "nfc test tobogán  acuático",
            "Nfc Test Tobogan Acuático",
        ):
            product, problem = picking._nfc_find_product(text, "")
            self.assertEqual((product, problem), (self.slide, ""), text)
        product, problem = picking._nfc_find_product("NFC test tobogán", "")
        self.assertEqual(problem, "unknown", "Only the whole name counts")

    def test_like_characters_are_literal(self):
        picking = self._picking()
        for text in ("NFCT-HIN-00_", "NFCT%", "NFC test bouncy%"):
            self.assertEqual(picking._nfc_find_product(text, "")[1], "unknown", text)

    def test_archived_and_other_company_products_are_ignored(self):
        other = self.env["res.company"].create({"name": "NFC other company"})
        self._product("NFC test far away", "NFCT-FAR-009", company_id=other.id)
        self._product("NFC test retired", "NFCT-OLD-010", active=False)
        picking = self._picking()
        self.assertEqual(picking._nfc_find_product("NFCT-FAR-009", "")[1], "unknown")
        self.assertEqual(picking._nfc_find_product("NFCT-OLD-010", "")[1], "unknown")

    def test_ambiguous_name_resolved_by_the_transfer(self):
        red = self._product("NFC test red baskets", "NFCT-CAN-101")
        twin = self._product("NFC test red baskets", "NFCT-CAN-102")
        picking = self._picking([(twin, 1)], origin="S00011")
        self.assertEqual(
            picking._nfc_find_product("NFC TEST RED BASKETS", ""), (twin, "")
        )
        result = self._picking([(self.castle, 1)]).nfc_scan("NFC TEST RED BASKETS")
        self.assertEqual((result["status"], result["code"]), ("error", "ambiguous"))
        self.assertIn(red.default_code, result["message"])

    # Transfers from an order ------------------------------------------------

    def test_order_transfer_counts_up_to_the_demand(self):
        picking = self._picking([(self.castle, 2)], origin="S00001")
        move = self._move(picking, self.castle)
        self.assertEqual(move.quantity, 2, "Odoo reserved the line")
        self.assertFalse(move.picked)

        result = picking.nfc_scan("NFCT-HIN-001", "04:00:01")
        self.assertEqual((result["status"], result["message"]), ("ok", "1 of 2"))
        self.assertEqual((move.quantity, move.picked), (1, True))
        self.assertEqual(
            (move.nfc_progress, move.nfc_progress_state), ("1 / 2", "partial")
        )

        result = picking.nfc_scan("NFCT-HIN-001", "04:00:02")
        self.assertEqual(result["message"], "2 of 2")
        self.assertEqual(
            (move.nfc_progress, move.nfc_progress_state), ("✓ 2 / 2", "done")
        )
        self.assertTrue(result["state"]["complete"])

        result = picking.nfc_scan("NFCT-HIN-001", "04:00:03")
        self.assertEqual(
            (result["status"], result["code"]), ("confirm", "extra_quantity")
        )
        self.assertEqual(move.quantity, 2, "Nothing changes before the answer")

        result = picking.nfc_scan("NFCT-HIN-001", "04:00:03", confirm="extra_quantity")
        self.assertEqual(result["status"], "ok")
        self.assertEqual((move.quantity, move.product_uom_qty), (3, 2))
        self.assertEqual(move.nfc_progress_state, "over")

    def test_product_not_in_the_order_asks_first(self):
        picking = self._picking([(self.castle, 1)], origin="S00002")
        result = picking.nfc_scan("NFCT-TOB-002", "04:00:11")
        self.assertEqual(
            (result["status"], result["code"]), ("confirm", "extra_product")
        )
        self.assertFalse(self._move(picking, self.slide))

        result = picking.nfc_scan("NFCT-TOB-002", "04:00:11", confirm="extra_product")
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["message"].startswith("New line"))
        move = self._move(picking, self.slide)
        self.assertEqual(
            (move.product_uom_qty, move.quantity, move.picked), (1, 1, True)
        )
        self.assertTrue(move.nfc_added)
        self.assertNotEqual(move.state, "draft", "Confirmed with the transfer")

    # Transfers made by hand ---------------------------------------------------

    def test_draft_transfer_without_order_adds_lines(self):
        picking = self._picking(confirm=False)
        self.assertEqual(picking.state, "draft")
        picking.nfc_scan("NFCT-HIN-001", "04:00:21")
        picking.nfc_scan("NFCT-HIN-001", "04:00:22")
        result = picking.nfc_scan("[NFCT-SIL-003] NFC test folding chairs", "04:00:23")
        self.assertEqual(result["message"], "New line · 1 in the transfer")
        self.assertEqual(self._move(picking, self.castle).product_uom_qty, 2)
        self.assertEqual(self._move(picking, self.chairs).product_uom_qty, 1)
        self.assertEqual(picking.state, "draft")
        state = picking.nfc_get_state()
        self.assertTrue(state["draft"])
        self.assertFalse(state["complete"])
        self.assertEqual([line["demand"] for line in state["lines"]], ["2", "1"])

    def test_ready_transfer_without_order_grows_without_asking(self):
        picking = self._picking([(self.castle, 1)])
        self.assertFalse(picking._nfc_has_order())
        picking.nfc_scan("NFCT-HIN-001", "04:00:31")
        result = picking.nfc_scan("NFCT-HIN-001", "04:00:32")
        self.assertEqual(result["status"], "ok")
        move = self._move(picking, self.castle)
        self.assertEqual((move.product_uom_qty, move.quantity), (2, 2))
        result = picking.nfc_scan("NFCT-TOB-002", "04:00:33")
        self.assertEqual(result["status"], "ok", "No question without an order")
        self.assertTrue(self._move(picking, self.slide).nfc_added)

    # Duplicates and undo ----------------------------------------------------

    def test_same_tag_is_not_counted_twice(self):
        picking = self._picking([(self.castle, 3)], origin="S00003")
        picking.nfc_scan("NFCT-HIN-001", "04:b1:b0:72")
        result = picking.nfc_scan("NFCT-HIN-001", "04-B1-B0-72")
        self.assertEqual((result["status"], result["code"]), ("duplicate", "duplicate"))
        self.assertEqual(self._move(picking, self.castle).quantity, 1)
        self.assertEqual(picking.nfc_scan_count, 1)
        # The same tag counts again in another transfer.
        other = self._picking([(self.castle, 1)], origin="S00004")
        self.assertEqual(other.nfc_scan("NFCT-HIN-001", "04:B1:B0:72")["status"], "ok")

    def test_undo_gives_back_the_reservation(self):
        picking = self._picking([(self.castle, 3)], origin="S00005")
        picking.nfc_scan("NFCT-HIN-001", "04:00:41")
        scan = picking.nfc_scan_ids
        result = picking.nfc_undo(scan.id)
        self.assertEqual(result["status"], "undone")
        move = self._move(picking, self.castle)
        self.assertEqual((move.quantity, move.picked), (3, False))
        self.assertTrue(scan.undone)
        self.assertEqual(picking.nfc_scan_count, 0)
        self.assertEqual(picking.nfc_undo(scan.id)["code"], "undo", "Only once")
        # The tag can be scanned again.
        self.assertEqual(picking.nfc_scan("NFCT-HIN-001", "04:00:41")["status"], "ok")

    def test_undo_keeps_the_other_scans(self):
        picking = self._picking([(self.castle, 3)], origin="S00006")
        picking.nfc_scan("NFCT-HIN-001", "04:00:51")
        picking.nfc_scan("NFCT-HIN-001", "04:00:52")
        first = picking.nfc_scan_ids.filtered(
            lambda scan: scan.tag_serial == "04:00:51"
        )
        picking.nfc_undo(first.id)
        move = self._move(picking, self.castle)
        self.assertEqual((move.quantity, move.picked), (1, True))

    def test_undo_removes_the_line_it_added(self):
        picking = self._picking([(self.castle, 1)])
        picking.nfc_scan("NFCT-TOB-002", "04:00:61")
        added = self._move(picking, self.slide)
        self.assertTrue(added.nfc_added)
        picking.nfc_undo(picking.nfc_scan_ids.id)
        self.assertFalse(added.exists())
        self.assertEqual(picking.move_ids.product_id, self.castle)

    def test_undo_in_a_draft_transfer(self):
        picking = self._picking(confirm=False)
        picking.nfc_scan("NFCT-HIN-001", "04:00:71")
        picking.nfc_scan("NFCT-HIN-001", "04:00:72")
        second, first = picking.nfc_scan_ids
        picking.nfc_undo(second.id)
        self.assertEqual(self._move(picking, self.castle).product_uom_qty, 1)
        picking.nfc_undo(first.id)
        self.assertFalse(picking.move_ids)

    # What cannot be counted -------------------------------------------------

    def test_errors(self):
        self._product(
            "NFC test setup service", "NFCT-SRV-201", type="service", is_storable=False
        )
        tracked = self._product(
            "NFC test numbered generator", "NFCT-GEN-202", tracking="serial"
        )
        picking = self._picking([(self.castle, 1)], origin="S00007")
        cases = [
            (("", ""), "empty"),
            (("   ", "zz"), "empty"),
            (("Nothing like this", ""), "unknown"),
            (("NFCT-SRV-201", ""), "not_goods"),
            ((tracked.default_code, ""), "tracked"),
        ]
        for (text, serial), code in cases:
            result = picking.nfc_scan(text, serial)
            self.assertEqual((result["status"], result["code"]), ("error", code), text)
        self.assertIn(
            "Nothing like this", picking.nfc_scan("Nothing like this")["message"]
        )
        self.assertFalse(picking.nfc_scan_ids)

    def test_closed_transfer_cannot_be_scanned(self):
        picking = self._picking([(self.castle, 1)], origin="S00008")
        picking.nfc_scan("NFCT-HIN-001", "04:00:81")
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        result = picking.nfc_scan("NFCT-HIN-001", "04:00:82")
        self.assertEqual((result["status"], result["code"]), ("error", "closed"))
        self.assertEqual(picking.nfc_undo(picking.nfc_scan_ids.id)["code"], "undo")

    # Validation -------------------------------------------------------------

    def test_partial_scan_asks_for_a_backorder(self):
        picking = self._picking([(self.castle, 2), (self.slide, 1)], origin="S00009")
        picking.nfc_scan("NFCT-HIN-001", "04:00:91")
        action = picking.button_validate()
        self.assertIsInstance(action, dict)
        self.assertEqual(action.get("res_model"), "stock.backorder.confirmation")

    def test_full_scan_validates(self):
        picking = self._picking([(self.castle, 2), (self.slide, 1)], origin="S00010")
        picking.nfc_scan("NFCT-HIN-001", "04:00:92")
        picking.nfc_scan("NFCT-HIN-001", "04:00:93")
        result = picking.nfc_scan("NFCT-TOB-002", "04:00:94")
        self.assertTrue(result["state"]["complete"])
        self.assertIs(picking.button_validate(), True)
        self.assertEqual(picking.state, "done")
        self.assertEqual(sum(picking.move_ids.mapped("quantity")), 3)

    # What the dialog shows ----------------------------------------------------

    def test_state_for_the_dialog(self):
        picking = self._picking([(self.castle, 2), (self.chairs, 1)], origin="S00012")
        picking.nfc_scan("NFCT-HIN-001", "04:00:A1")
        state = picking.nfc_get_state()
        self.assertEqual(state["name"], picking.name)
        self.assertEqual(state["origin"], "S00012")
        self.assertTrue(state["has_order"])
        self.assertFalse(state["draft"])
        self.assertEqual(
            [
                (line["code"], line["scanned"], line["demand"], line["progress"])
                for line in state["lines"]
            ],
            [("NFCT-HIN-001", "1", "2", "partial"), ("NFCT-SIL-003", "0", "1", "todo")],
        )
        self.assertEqual((state["total_scanned"], state["total_demand"]), ("1", "3"))
        self.assertEqual(state["percent"], 33)
        self.assertEqual(state["recent"][0]["name"], self.castle.name)
        self.assertEqual(state["recent"][0]["progress"], "1 / 2")
        action = picking.action_nfc_scans()
        self.assertEqual(action["domain"], [("picking_id", "=", picking.id)])

    def test_numbers_as_a_person_writes_them(self):
        number = self.env["stock.move"]._nfc_number
        self.assertEqual(number(2.0), "2")
        self.assertEqual(number(1.5), "1.5")
