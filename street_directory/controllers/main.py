from odoo import http
from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale


class StreetDirectoryController(http.Controller):
    @http.route(
        "/shop/get_streets_by_city", type="json", auth="public", website=True
    )
    def get_streets_by_city(self, city_id=None, **kw):
        """Streets of a city, for the street dropdown of the shop address form
        (see static/src/js/checkout_street_directory.js)."""
        try:
            city_id = int(city_id)
        except (TypeError, ValueError):
            return []
        # sudo: portal customers have no access rights on the directory; only
        # the id and the name of the streets are returned.
        return (
            request.env["street.directory"]
            .sudo()
            .search_read([("city_id", "=", city_id)], ["id", "name"])
        )


class WebsiteSaleStreetDirectory(WebsiteSale):
    def _validate_address_values(
        self,
        address_values,
        partner_sudo,
        address_type,
        use_delivery_as_billing,
        required_fields,
        is_main_address,
        **kwargs,
    ):
        """Reject a city or a street that does not exist, or a street of
        another city: the address is created with sudo, so the ids sent by
        the browser must be checked here."""
        invalid_fields, missing_fields, error_messages = (
            super()._validate_address_values(
                address_values,
                partner_sudo,
                address_type,
                use_delivery_as_billing,
                required_fields,
                is_main_address,
                **kwargs,
            )
        )
        env = request.env
        city = env["af.city"]
        city_id = address_values.get("x_city_id")
        if city_id:
            city = env["af.city"].sudo().browse(int(city_id)).exists()
            if not city:
                invalid_fields.add("x_city_id")
                error_messages.append(env._("The selected city does not exist."))
        street_id = address_values.get("x_calle_id")
        if street_id:
            street = env["street.directory"].sudo().browse(int(street_id)).exists()
            if not street or (city and street.city_id != city):
                invalid_fields.add("x_calle_id")
                error_messages.append(
                    env._("The selected street does not belong to the selected city.")
                )
        return invalid_fields, missing_fields, error_messages
