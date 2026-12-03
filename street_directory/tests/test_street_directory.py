import json

from odoo.tests import HttpCase, tagged

from odoo.addons.website.tools import MockRequest
from odoo.addons.website_sale.tests.common import WebsiteSaleCommon

from ..controllers.main import WebsiteSaleStreetDirectory


class StreetDirectoryCommon(WebsiteSaleCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.city_a, cls.city_b = cls.env["af.city"].create(
            [{"name": "Test City A"}, {"name": "Test City B"}]
        )
        cls.street_a1, cls.street_a2, cls.street_b1 = cls.env[
            "street.directory"
        ].create(
            [
                {"name": "Main Street", "city_id": cls.city_a.id},
                {"name": "Church Street", "city_id": cls.city_a.id},
                {"name": "Harbour Street", "city_id": cls.city_b.id},
            ]
        )


@tagged("post_install", "-at_install")
class TestStreetDirectoryRoute(HttpCase, StreetDirectoryCommon):
    def test_01_route_returns_streets_of_the_city(self):
        """The street dropdown of the shop gets the streets of the city."""
        streets = self.make_jsonrpc_request(
            "/shop/get_streets_by_city", {"city_id": self.city_a.id}
        )
        self.assertEqual(
            {street["id"] for street in streets},
            {self.street_a1.id, self.street_a2.id},
        )
        self.assertEqual(set(streets[0]), {"id", "name"})

    def test_02_route_without_valid_city(self):
        for city_id in (None, "", "abc", 0):
            self.assertEqual(
                self.make_jsonrpc_request(
                    "/shop/get_streets_by_city", {"city_id": city_id}
                ),
                [],
            )


@tagged("post_install", "-at_install")
class TestStreetDirectoryCheckout(StreetDirectoryCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website.company_id.x_enable_street_directory = True
        cls.controller = WebsiteSaleStreetDirectory()
        cls.address_values = {
            "name": "Delivery address",
            "email": "delivery@example.com",
            "phone": "+34600000000",
            "street": "Main Street, 14",
            "city": "Test City A",
            "zip": "03001",
            "country_id": cls.env.ref("base.es").id,
            "address_type": "delivery",
        }

    def _submit(self, **values):
        """Submit the address form of the shop and return its JSON answer and
        the addresses it created."""
        partner = self.env.user.partner_id
        partner.active = True
        order = self._create_so(partner_id=partner.id)
        with MockRequest(self.env, website=self.website, sale_order_id=order.id) as req:
            req.httprequest.method = "POST"
            result = self.controller.shop_address_submit(
                **dict(self.address_values, **values)
            )
        # The route decorator wraps the JSON string in a response
        data = result.get_data(as_text=True) if hasattr(result, "get_data") else result
        created = self.env["res.partner"].search(
            [("email", "=", self.address_values["email"])]
        )
        return json.loads(data), created

    def test_03_fields_writable_from_the_shop(self):
        writable = self.env["ir.model"]._get("res.partner")._get_form_writable_fields()
        for field_name in ("x_city_id", "x_calle_id", "x_street_number"):
            self.assertIn(field_name, writable)

    def test_04_checkout_saves_city_and_street(self):
        result, address = self._submit(
            x_city_id=str(self.city_a.id),
            x_calle_id=str(self.street_a1.id),
            x_street_number="14, 3B",
        )
        self.assertNotIn("invalid_fields", result, result)
        self.assertEqual(len(address), 1, result)
        self.assertEqual(address.x_city_id, self.city_a)
        self.assertEqual(address.x_calle_id, self.street_a1)
        self.assertEqual(address.x_street_number, "14, 3B")
        self.assertEqual(address.street, "Main Street, 14, 3B")
        self.assertEqual(address.city, "Test City A")

    def test_05_checkout_rejects_street_of_another_city(self):
        result, address = self._submit(
            x_city_id=str(self.city_a.id),
            x_calle_id=str(self.street_b1.id),
            x_street_number="1",
        )
        self.assertIn("x_calle_id", result["invalid_fields"])
        self.assertFalse(address)

    def test_06_checkout_rejects_unknown_city_and_street(self):
        missing_id = str(self.street_b1.id + 1000000)
        result, address = self._submit(
            x_city_id=missing_id, x_calle_id=missing_id, x_street_number="1"
        )
        self.assertIn("x_city_id", result["invalid_fields"])
        self.assertIn("x_calle_id", result["invalid_fields"])
        self.assertFalse(address)
