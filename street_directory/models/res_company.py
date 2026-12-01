from odoo import models, fields

class ResCompany(models.Model):
    _inherit = 'res.company'

    x_enable_street_directory = fields.Boolean(
        string='Enable Street Directory Dropdown',
        default=False,
        help="Si está marcado, el campo de dirección del contacto será reemplazado por un menú desplegable de direcciones."
    )
