from odoo import models, fields

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # Campos específicos para el Brochure, separados de la descripción web o del ticket
    brochure_description = fields.Html(string='Descripción Comercial (Presentación)')
    brochure_benefits = fields.Html(string='Beneficios y Especificaciones (Presentación)')