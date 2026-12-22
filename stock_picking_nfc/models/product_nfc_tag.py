# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ProductNfcTag(models.Model):
    """A physical NFC tag written from Odoo.

    Each piece of equipment has its own tag, so a product may have several.
    All of them hold the same text (the internal reference): the serial
    number of the chip, unique and set at the factory, is what tells one
    piece from another, so the same tag is never counted twice and a scan
    still finds the product if its internal reference changes later.

    A broken or lost tag is retired, not deleted: a retired tag no longer
    counts in transfers, and writing it again from Odoo brings it back.
    """

    _name = "product.nfc.tag"
    _description = "NFC tag written from Odoo"
    _order = "written_on desc, id desc"
    _rec_name = "serial"

    active = fields.Boolean(default=True)
    serial = fields.Char(
        "Serial number",
        required=True,
        index=True,
        readonly=True,
        help="Serial number of the chip, set at the factory: no two tags share it.",
    )
    product_id = fields.Many2one(
        "product.product",
        required=True,
        index=True,
        ondelete="cascade",
        readonly=True,
    )
    product_code = fields.Char(
        "Internal reference",
        related="product_id.default_code",
        help="Current internal reference of the product.",
    )
    product_image = fields.Image(
        "Product image", related="product_id.image_128", max_width=128
    )
    company_id = fields.Many2one(
        related="product_id.company_id", store=True, index=True
    )
    text = fields.Char("Written text", required=True, readonly=True)
    previous_text = fields.Char(
        "Text before writing",
        readonly=True,
        help="What the tag said before Odoo wrote it.",
    )
    written_on = fields.Datetime(
        "Written on", default=fields.Datetime.now, required=True, readonly=True
    )
    user_id = fields.Many2one(
        "res.users",
        "Written by",
        default=lambda self: self.env.user,
        readonly=True,
    )
    retired_on = fields.Datetime("Retired on", readonly=True)
    retired_by_id = fields.Many2one("res.users", "Retired by", readonly=True)

    _sql_constraints = [  # noqa: RUF012 (Odoo class attribute)
        ("serial_unique", "unique(serial)", "This tag is already registered."),
    ]

    def write(self, vals):
        # Also through the standard «Archive» and «Unarchive» actions.
        if "active" in vals and "retired_on" not in vals:
            if vals["active"]:
                vals = dict(vals, retired_on=False, retired_by_id=False)
            else:
                vals = dict(
                    vals, retired_on=fields.Datetime.now(), retired_by_id=self.env.uid
                )
        return super().write(vals)

    def action_nfc_retire(self):
        """Broken or lost tag: it stops counting in transfers."""
        self.filtered("active").write({"active": False})
        return True

    def action_nfc_restore(self):
        self.filtered(lambda tag: not tag.active).write({"active": True})
        return True
