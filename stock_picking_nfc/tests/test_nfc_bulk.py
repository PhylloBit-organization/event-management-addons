# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import tagged

from .common import NfcCase


@tagged("post_install", "-at_install")
class TestNfcBulk(NfcCase):
    """One tag for the whole pile: each scan says how many."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.chairs.nfc_count_mode = "bulk"
        cls.env["stock.quant"]._update_available_quantity(cls.chairs, cls.stock, 480.0)

    def _scan(self, picking, quantity=0, **options):
        return picking.nfc_scan("NFCT-SIL-003", "04:0B", quantity=quantity, **options)

    def test_a_pile_asks_how_many(self):
        picking = self._picking([(self.chairs, 200)], origin="S00031")
        move = self._move(picking, self.chairs)
        result = self._scan(picking)
        self.assertEqual((result["status"], result["suggested"]), ("quantity", 200))
        self.assertFalse(picking.nfc_scan_ids, "Nothing is counted before the answer")

        result = self._scan(picking, 120)
        self.assertEqual((result["status"], result["message"]), ("ok", "120 of 200"))
        self.assertEqual((move.quantity, move.picked), (120, True))
        self.assertEqual(self._scan(picking)["suggested"], 80, "The same tag, again")
        self.assertTrue(self._scan(picking, 80)["state"]["complete"])

    def test_more_than_ordered_asks_first(self):
        picking = self._picking([(self.chairs, 50)], origin="S00032")
        move = self._move(picking, self.chairs)
        result = self._scan(picking, 60)
        self.assertEqual(result["code"], "extra_quantity")
        self.assertFalse(move.picked)
        self._scan(picking, 60, confirm="extra_quantity")
        self.assertEqual((move.quantity, move.product_uom_qty), (60, 50))

    def test_undo_takes_the_whole_quantity_back(self):
        picking = self._picking([(self.chairs, 200)], origin="S00033")
        move = self._move(picking, self.chairs)
        self._scan(picking, 120)
        self._scan(picking, 30)
        last = picking.nfc_get_state()["recent"][0]
        self.assertEqual(last["quantity"], "30")
        picking.nfc_undo(last["id"])
        self.assertEqual(move.quantity, 120)

    def test_a_pile_for_several_lines(self):
        """The same chairs for two parts of the event: two lines, one count."""
        picking = self._picking([(self.chairs, 120)], origin="S00034")
        second = self._move(picking, self.chairs).copy({"product_uom_qty": 80})
        second._action_confirm(merge=False)
        first = self._move(picking, self.chairs) - second
        self.assertEqual(self._scan(picking)["suggested"], 200)
        self._scan(picking, 150)
        self.assertEqual((first.quantity, second.quantity), (120, 30))
        recent = picking.nfc_get_state()["recent"]
        self.assertEqual([scan["quantity"] for scan in recent], ["150"])
        self.assertEqual(picking.nfc_scan_count, 1)
        picking.nfc_undo(recent[0]["id"])
        self.assertFalse(first.picked or second.picked)

    def test_a_draft_grows_with_the_quantity(self):
        picking = self._picking(confirm=False)
        self.assertEqual(self._scan(picking)["suggested"], 0)
        self._scan(picking, 200)
        self.assertEqual(self._move(picking, self.chairs).product_uom_qty, 200)

    def test_a_piece_with_its_tag_is_one(self):
        picking = self._picking([(self.castle, 3)], origin="S00035")
        move = self._move(picking, self.castle)
        picking.nfc_scan("NFCT-HIN-001", "04:01", quantity=3)
        self.assertEqual(move.quantity, 1)
        # Typed by hand there is no tag: the quantity is what counts.
        picking.nfc_scan("NFCT-HIN-001", quantity=2)
        self.assertEqual(move.quantity, 3)


@tagged("post_install", "-at_install")
class TestNfcBoard(NfcCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["product.nfc.tag"]
        cls.castle.nfc_register_tag("04:B0:01", "NFCT-HIN-001")
        cls.castle.nfc_register_tag("04:B0:02", "NFCT-HIN-001")
        cls.chairs.nfc_count_mode = "bulk"

    def _names(self, **options):
        board = self.Tag.nfc_board(search="NFCT-", **options)
        return [card["code"] for card in board["products"]], board["total"]

    def test_each_figure_has_its_products(self):
        self.assertEqual(self._names(), (["NFCT-HIN-001"], 1))
        self.assertEqual(self._names(kind="bulk"), (["NFCT-SIL-003"], 1))
        missing = (["NFCT-SIL-003", "NFCT-TOB-002"], 2)
        self.assertEqual(self._names(kind="missing"), missing)
        self.assertEqual(self._names(kind="retired"), ([], 0))
        self.castle.nfc_tag_ids.action_nfc_retire()
        self.assertEqual(self._names(kind="retired"), (["NFCT-HIN-001"], 1))

    def test_search_by_the_chip(self):
        board = self.Tag.nfc_board(search="04:B0:02")
        self.assertEqual([card["id"] for card in board["products"]], self.castle.ids)

    def test_the_figures_follow_the_tags(self):
        before = self.Tag.nfc_board()["figures"]
        self.slide.nfc_register_tag("04:B0:03", "NFCT-TOB-002")
        after = self.Tag.nfc_board()["figures"]
        self.assertEqual(after["tags"], before["tags"] + 1)
        self.assertEqual(after["tagged"], before["tagged"] + 1)
        self.assertEqual(after["missing"], before["missing"] - 1)

    def test_the_panel_of_a_product(self):
        picking = self._picking([(self.castle, 2)], origin="S00041")
        picking.nfc_scan("NFCT-HIN-001", "04:B0:01")
        panel = self.Tag.nfc_board_product(self.castle.id)
        self.assertEqual((panel["count"], len(panel["tags"])), (2, 2))
        self.assertEqual(panel["recent"][0]["picking"], picking.name)
        self.castle.default_code = "NFCT-HIN-900"
        panel = self.Tag.nfc_board_product(self.castle.id)
        self.assertTrue(all(tag["is_old"] for tag in panel["tags"]))
        panel = self.Tag.nfc_board_set_bulk(self.castle.id, True)
        self.assertTrue(panel["bulk"])

    def test_only_the_company_in_use(self):
        other = self.env["res.company"].create({"name": "NFC other company"})
        far = self._product("NFC test far", "NFCT-FAR-009", company_id=other.id)
        far.nfc_register_tag("04:B0:09", "NFCT-FAR-009")
        self.assertNotIn("NFCT-FAR-009", self._names()[0])
        self.assertFalse(self.Tag.nfc_board_product(far.id))
