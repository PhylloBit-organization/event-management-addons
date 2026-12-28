from odoo import models


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _get_brochure_images(self):
        """Return up to three images (base64): the main one and two smaller ones.

        The extra images come from the eCommerce gallery, which only exists when
        ``website_sale`` is installed. Reduced sizes keep the PDF light.
        """
        self.ensure_one()
        records = [self]
        if "product_template_image_ids" in self.product_tmpl_id._fields:
            records += list(self.product_tmpl_id.product_template_image_ids)
        records = [record for record in records if record.image_1920][:3]
        return [
            record.image_512 if index else record.image_1024
            for index, record in enumerate(records)
        ]
