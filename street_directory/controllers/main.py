from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.main import WebsiteSale

class WebsiteSaleStreetDirectory(WebsiteSale):

    def _checkout_form_save(self, mode, checkout, all_values):
        # Llamamos al método original de Odoo para que cree/actualice el registro
        res = super()._checkout_form_save(mode, checkout, all_values)
        
        # Obtenemos el ID del partner que se acaba de crear o actualizar
        partner_id = request.website.sale_get_order().partner_id.id
        partner = request.env['res.partner'].sudo().browse(partner_id)
        
        # Si estamos en el proceso de checkout y recibimos nuestros campos
        if all_values.get('x_city_id') or all_values.get('x_calle_id'):
            # Forzamos la actualización de estos campos en el partner de la orden
            vals = {
                'x_city_id': int(all_values.get('x_city_id')) if all_values.get('x_city_id') else False,
                'x_calle_id': int(all_values.get('x_calle_id')) if all_values.get('x_calle_id') else False,
                'x_street_number': all_values.get('x_street_number', ''),
            }
            partner.sudo().write(vals)
            
        return res