from odoo import models, fields

class AfCity(models.Model):
    _name = 'af.city'
    _description = 'Ciudades Operativas Aguaflash'
    _order = 'name'

    name = fields.Char(string='Nombre de la Ciudad', required=True, index=True)