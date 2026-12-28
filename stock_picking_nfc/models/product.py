# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.tools import format_date

from ..tools.nfc_text import clean_serial, clean_text


class ProductProduct(models.Model):
    _inherit = "product.product"

    nfc_tag_ids = fields.One2many("product.nfc.tag", "product_id", "NFC tags")
    nfc_tag_summary = fields.Char("NFC tag", compute="_compute_nfc_tag_summary")
    nfc_tag_count = fields.Integer("NFC tags", compute="_compute_nfc_tag_summary")

    @api.depends("nfc_tag_ids.text", "nfc_tag_ids.written_on")
    def _compute_nfc_tag_summary(self):
        for product in self:
            product.nfc_tag_summary = product._nfc_tag_summary()
            product.nfc_tag_count = len(product.nfc_tag_ids)

    def _nfc_is_bulk(self):
        """One tag for the whole pile: each scan asks how many."""
        self.ensure_one()
        return self.nfc_count_mode == "bulk"

    def action_nfc_tags(self):
        """The tags of this product (smart button of the form)."""
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "stock_picking_nfc.action_product_nfc_tag"
        )
        action["domain"] = [("product_id", "in", self.ids)]
        action["context"] = {"create": False}
        return action

    def _nfc_tag_summary(self):
        self.ensure_one()
        tags = self.nfc_tag_ids.sorted(
            lambda tag: (tag.written_on, tag.id), reverse=True
        )
        if not tags:
            return self.env._("None written from Odoo yet")
        last = tags[0]
        day = format_date(
            self.env, fields.Datetime.context_timestamp(self, last.written_on)
        )
        if len(tags) == 1:
            return self.env._(
                "Written on %(date)s · reads “%(text)s”", date=day, text=last.text
            )
        return self.env._(
            "%(count)s tags · the last one written on %(date)s · reads “%(text)s”",
            count=len(tags),
            date=day,
            text=last.text,
        )

    def nfc_write_info(self):
        """What «Write NFC tag» needs: the reference to write, or why it cannot."""
        self.ensure_one()
        info = {
            "product_id": self.id,
            "name": self.with_context(display_default_code=False).display_name,
            "code": self.default_code or "",
            "summary": self._nfc_tag_summary(),
            "bulk": self._nfc_is_bulk(),
            "problem": "",
            "message": "",
        }
        if self.type != "consu":
            info["problem"] = "not_goods"
            info["message"] = self.env._(
                "Only goods go in transfers: services and combos have no tag."
            )
        elif not info["code"]:
            info["problem"] = "no_code"
            info["message"] = self.env._(
                "Give the product an internal reference first: "
                "it is what the tag will hold."
            )
        return info

    def nfc_register_tag(self, serial, text, previous_text=""):
        """Remember a tag just written with this product's reference."""
        self.ensure_one()
        serial = clean_serial(serial)
        if serial:
            values = {
                "product_id": self.id,
                "text": clean_text(text) or self.default_code or self.display_name,
                "previous_text": clean_text(previous_text),
                "user_id": self.env.uid,
                "written_on": fields.Datetime.now(),
                # Writing a retired tag again brings it back.
                "active": True,
            }
            # sudo: the serial is unique in the whole database, so a chip last
            # written for a product of another company must be found to move it.
            tag = (
                self.env["product.nfc.tag"]
                .sudo()
                .with_context(active_test=False)
                .search([("serial", "=", serial)], limit=1)
            )
            if tag:
                tag.write(values)
            else:
                self.env["product.nfc.tag"].create(dict(values, serial=serial))
        self.invalidate_recordset(["nfc_tag_ids", "nfc_tag_summary", "nfc_tag_count"])
        return {
            "summary": self._nfc_tag_summary(),
            "serial": serial,
            "count": len(self.nfc_tag_ids),
        }


class ProductTemplate(models.Model):
    _inherit = "product.template"

    nfc_count_mode = fields.Selection(
        [("piece", "Piece by piece"), ("bulk", "In bulk")],
        "Count with NFC",
        default="piece",
        required=True,
        help="Piece by piece: each piece has its own tag and counts once.\n"
        "In bulk: one tag for the whole pile (chairs, tables…). Each scan asks how "
        "many, and the same tag can be scanned again to add more.",
    )
    nfc_tag_summary = fields.Char("NFC tag", compute="_compute_nfc_tag_summary")
    nfc_tag_count = fields.Integer("NFC tags", compute="_compute_nfc_tag_summary")

    @api.depends(
        "product_variant_ids.nfc_tag_summary", "product_variant_ids.nfc_tag_count"
    )
    def _compute_nfc_tag_summary(self):
        for template in self:
            variants = template.product_variant_ids
            template.nfc_tag_summary = (
                variants.nfc_tag_summary if len(variants) == 1 else False
            )
            template.nfc_tag_count = sum(variants.mapped("nfc_tag_count"))

    def action_nfc_tags(self):
        return self.product_variant_ids.action_nfc_tags()

    def nfc_write_info(self):
        self.ensure_one()
        if self.product_variant_count != 1:
            return {
                "product_id": False,
                "name": self.display_name,
                "code": "",
                "summary": "",
                "bulk": self.nfc_count_mode == "bulk",
                "problem": "variants",
                "message": self.env._(
                    "This product has variants: write each tag from its variant."
                ),
            }
        return self.product_variant_id.nfc_write_info()
