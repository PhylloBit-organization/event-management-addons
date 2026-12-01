from odoo import models, fields

class SaleBrochureTemplate(models.Model):
    _name = 'sale.brochure.template'
    _description = 'Plantilla de Presentación Comercial'
    
    name = fields.Char(string='Nombre de la Plantilla', required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', string='Compañía', default=lambda self: self.env.company)
    
    # Campos de imagen para la Presentación
    cover_image = fields.Image(string='Portada (A4 Horizontal)', max_width=1920, max_height=1920)
    about_image = fields.Image(string='Nuestra Empresa (A4)', max_width=1920, max_height=1920)
    products_image = fields.Image(string='Productos (A4)', max_width=1920, max_height=1920) # NUEVO CAMPO
    warranty_image = fields.Image(string='Garantía (A4)', max_width=1920, max_height=1920)
    map_image = fields.Image(string='Mapa de Clientes (A4)', max_width=1920, max_height=1920)