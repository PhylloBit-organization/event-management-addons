import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


class SaleBrochureTemplate(models.Model):
    _name = "sale.brochure.template"
    _description = "Sales Presentation Template"

    name = fields.Char(string="Template Name", required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        help="Leave empty to share the template between all companies.",
    )

    primary_color = fields.Char(
        default="#1B365D",
        required=True,
        help="Headings, and cover background when there is no cover image.",
    )
    accent_color = fields.Char(
        default="#3498DB", required=True, help="Border of the benefits block."
    )

    # Full page images. 1920 px on an A4 landscape page is about 164 dpi.
    cover_image = fields.Image(
        string="Cover (A4 landscape)", max_width=1920, max_height=1920
    )
    about_image = fields.Image(
        string="About Us (A4 landscape)", max_width=1920, max_height=1920
    )
    products_image = fields.Image(
        string="Products Background (A4 landscape)", max_width=1920, max_height=1920
    )
    warranty_image = fields.Image(
        string="Warranty (A4 landscape)", max_width=1920, max_height=1920
    )
    map_image = fields.Image(
        string="Customer Map (A4 landscape)", max_width=1920, max_height=1920
    )

    @api.constrains("primary_color", "accent_color")
    def _check_colors(self):
        for template in self:
            for color in (template.primary_color, template.accent_color):
                if not HEX_COLOR.fullmatch(color or ""):
                    raise ValidationError(
                        _("Colors must use the #RRGGBB format, e.g. #1B365D.")
                    )
