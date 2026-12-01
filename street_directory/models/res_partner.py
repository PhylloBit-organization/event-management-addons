from odoo import models, fields, api

class ResPartner(models.Model):
    _inherit = 'res.partner'

    x_city_id = fields.Many2one('af.city', string='Ciudad (Aguaflash)', help='Ciudad operativa.')
    x_calle_id = fields.Many2one('street.directory', string='Seleccionar Calle (Dir.)')
    x_street_number = fields.Char(string='Número/Portal')
    x_franja_horaria = fields.Char(string='Franja Horaria')
    x_ascensor = fields.Boolean(string='Ascensor', default=False)
    
    x_is_street_directory_enabled = fields.Boolean(
        compute='_compute_x_is_street_directory_enabled',
        string='Is Street Directory Enabled',
        store=False
    )

    @api.depends('company_id')
    def _compute_x_is_street_directory_enabled(self):
        current_company = self.env.company
        enabled = current_company.x_enable_street_directory if current_company else False
        for partner in self:
            partner.x_is_street_directory_enabled = enabled

    @api.onchange('x_city_id', 'x_calle_id', 'x_street_number')
    def _onchange_street_directory_sync(self):
        for partner in self:
            if partner.x_is_street_directory_enabled:
                if partner.x_city_id:
                    partner.city = partner.x_city_id.name
                if partner.x_calle_id:
                    addr_string = partner.x_calle_id.name
                    if partner.x_street_number:
                        addr_string += f", {partner.x_street_number}"
                    partner.street = addr_string

    @api.model_create_multi
    def create(self, vals_list):
        current_company = self.env.company
        if current_company and current_company.x_enable_street_directory:
            for vals in vals_list:
                # Sincronizamos silenciosamente sin bloquear a Odoo con Validations Errors
                if vals.get('x_city_id'):
                    city_obj = self.env['af.city'].browse(vals['x_city_id'])
                    vals['city'] = city_obj.name
                if vals.get('x_calle_id'):
                    street_obj = self.env['street.directory'].browse(vals['x_calle_id'])
                    vals['street'] = f"{street_obj.name}, {vals.get('x_street_number', '')}"
                    vals['country_id'] = self.env.ref('base.es').id
                    
        return super(ResPartner, self).create(vals_list)

    def write(self, vals):
        current_company = self.env.company
        if current_company and current_company.x_enable_street_directory:
            for partner in self:
                future_city_id = vals.get('x_city_id', partner.x_city_id.id if partner.x_city_id else False)
                future_calle_id = vals.get('x_calle_id', partner.x_calle_id.id if partner.x_calle_id else False)
                future_number = vals.get('x_street_number', partner.x_street_number)
                
                if future_city_id:
                    vals['city'] = self.env['af.city'].browse(future_city_id).name
                
                if future_calle_id:
                    st_name = self.env['street.directory'].browse(future_calle_id).name
                    vals['street'] = f"{st_name}, {future_number}" if future_number else st_name
                    vals['country_id'] = self.env.ref('base.es').id
                    
        return super(ResPartner, self).write(vals)