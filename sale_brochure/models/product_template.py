from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # Specific to the presentation, apart from the website and sales descriptions
    brochure_description = fields.Html(string="Sales Description (Presentation)")
    brochure_benefits = fields.Html(
        string="Benefits and Specifications (Presentation)"
    )
