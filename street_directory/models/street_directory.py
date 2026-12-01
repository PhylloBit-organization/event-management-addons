from odoo import models, fields

class StreetDirectory(models.Model):
    _name = 'street.directory'
    _description = 'Directorio de Calles'
    _order = 'city_id, name'

    name = fields.Char(string='Nombre de la Calle', required=True, index=True)
    city_id = fields.Many2one(
        'af.city', 
        string='Ciudad', 
        required=True, 
        ondelete='cascade',
        help="Ciudad a la que pertenece esta calle."
    )