from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    aguaflash_zip = fields.Char(string="Código postal (web)", copy=False)
    aguaflash_lift = fields.Selection(
        [("yes", "Con ascensor"), ("no", "Sin ascensor")],
        string="Ascensor",
        copy=False,
    )
    aguaflash_floor = fields.Char(string="Planta", copy=False)
