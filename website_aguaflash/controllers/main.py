import re

from werkzeug.exceptions import NotFound

from odoo import fields, http
from odoo.http import request
from odoo.tools import clean_context

from odoo.addons.website.controllers.main import Website
from odoo.addons.website_sale.controllers.main import WebsiteSale

# First two digits of a Spanish postal code -> province code in Odoo (res.country.state)
ZIP_STATE_CODES = {
    "01": "VI", "02": "AB", "03": "A", "04": "AL", "05": "AV", "06": "BA", "07": "PM",
    "08": "B", "09": "BU", "10": "CC", "11": "CA", "12": "CS", "13": "CR", "14": "CO",
    "15": "C", "16": "CU", "17": "GI", "18": "GR", "19": "GU", "20": "SS", "21": "H",
    "22": "HU", "23": "J", "24": "LE", "25": "L", "26": "LO", "27": "LU", "28": "M",
    "29": "MA", "30": "MU", "31": "NA", "32": "OR", "33": "O", "34": "P", "35": "GC",
    "36": "PO", "37": "SA", "38": "TF", "39": "S", "40": "SG", "41": "SE", "42": "SO",
    "43": "T", "44": "TE", "45": "TO", "46": "V", "47": "VA", "48": "BI", "49": "ZA",
    "50": "Z", "51": "CE", "52": "ME",
}  # fmt: skip
FLOORS = ("Bajo", "1ª planta", "2ª planta", "3ª planta o más")
MAX_QTY = 20
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
VERSION = "3"


def _aguaflash_website():
    website = request.website
    if not website.aguaflash_design:
        raise NotFound()
    return website


def _aguaflash_products(kind):
    """Published plans or packs of the current website, with their shop prices."""
    website = request.website
    templates = request.env["product.template"].search(
        [
            ("aguaflash_kind", "=", kind),
            ("sale_ok", "=", True),
            ("is_published", "=", True),
        ]
        + website.website_domain(),
        order="aguaflash_sequence, id",
    )
    prices = templates._get_sales_prices(website)
    products = []
    for template in templates:
        price = prices.get(template.id, {})
        amount = price.get("price_reduce", template.list_price)
        products.append(
            {
                "tmpl": template,
                "title": template.aguaflash_title or template.name,
                "price": amount,
                "base_price": price.get("base_price"),
                "cents": int(round(amount * 100)),
                "jugs": max(template.aguaflash_jugs, 0),
                "max_qty": template.aguaflash_max_qty or MAX_QTY,
            }
        )
    return products


def _aguaflash_values(page):
    website = request.website
    company = website.company_id.sudo()
    phone = website.aguaflash_phone or company.phone or ""
    instagram = (website.aguaflash_instagram or "").lstrip("@").strip()
    cart = website.sale_get_order()
    return {
        "aguaflash_page": page,
        "aguaflash_version": VERSION,
        "af_phone": phone,
        "af_phone_href": "tel:" + re.sub(r"[^\d+]", "", phone) if phone else "",
        "af_email": company.email or "",
        "af_address": ", ".join(filter(None, [company.street, company.city])),
        "af_legal_name": (company.parent_id or company).name,
        "af_instagram": instagram,
        "af_instagram_url": f"https://www.instagram.com/{instagram}/" if instagram else "",
        "af_cart_qty": int(cart.cart_quantity) if cart else 0,
        "af_year": fields.Date.context_today(website).year,
        "af_logged": not request.env.user._is_public(),
    }


class AguaflashHome(Website):
    @http.route()
    def index(self, **kw):
        if not request.website.aguaflash_design:
            return super().index(**kw)
        values = _aguaflash_values("home")
        values.update(
            {
                "af_plans": _aguaflash_products("plan"),
                "af_packs": _aguaflash_products("pack"),
            }
        )
        return request.render("website_aguaflash.home", values)


class AguaflashShop(WebsiteSale):
    @http.route("/contratar", type="http", auth="public", website=True, sitemap=True)
    def aguaflash_funnel(self, plan=None, pack=None, modo=None, **kw):
        website = _aguaflash_website()
        mode = "pack" if (pack or modo == "packs") else "plan"
        values = _aguaflash_values("funnel")
        values.update(
            {
                "af_mode": mode,
                "af_products": _aguaflash_products(mode),
                "af_selected": plan if mode == "plan" else pack,
                "af_zip_prefixes": ",".join(website._aguaflash_zip_list()),
                "af_zip_area": website._aguaflash_zip_area(),
            }
        )
        return request.render("website_aguaflash.funnel", values)

    @http.route(
        "/aguaflash/pedido", type="json", auth="public", methods=["POST"], website=True
    )
    def aguaflash_order(self, mode=None, lines=None, delivery=None, contact=None, **kw):
        """Put the chosen plan or packs in the cart, keep the delivery answers on the
        order, create the customer when the cart is anonymous, and send to checkout."""
        website = _aguaflash_website()
        mode = "pack" if mode == "pack" else "plan"
        delivery = delivery or {}
        contact = contact or {}

        items = self._aguaflash_items(mode, lines or [])
        if not items:
            return {"error": "Elige al menos un producto."}

        zip_code = str(delivery.get("zip") or "").strip()
        if not re.fullmatch(r"\d{5}", zip_code):
            return {"error": "Revisa el código postal."}
        if not website._aguaflash_zip_allowed(zip_code):
            return {"error": "Todavía no repartimos en ese código postal."}
        lift = {"si": "yes", "yes": "yes", "no": "no"}.get(delivery.get("lift"))
        if not lift:
            return {"error": "Indica si el edificio tiene ascensor."}
        floor = delivery.get("floor") if delivery.get("floor") in FLOORS else False
        if lift == "no" and not floor:
            return {"error": "Indica la planta."}

        order = website.sale_get_order(force_create=True)
        if order.state != "draft":
            website.sale_reset()
            order = website.sale_get_order(force_create=True)

        if order._is_anonymous_cart():
            contact_values = self._aguaflash_contact_values(contact, zip_code)
            if isinstance(contact_values, str):
                return {"error": contact_values}
        else:
            contact_values = None

        # The flow decides the plans (or the packs) of the cart; any other product the
        # customer added from the shop stays. Plan mode: only the chosen plan remains.
        # Pack mode: each pack ends with the quantity chosen in the flow.
        chosen = {template.id for template, _qty in items}
        same_kind = {product["tmpl"].id for product in _aguaflash_products(mode)}
        for line in order.order_line.filtered(
            lambda sol: not sol.is_delivery
            and not sol.combo_item_id
            and sol.product_template_id.id in same_kind
            and sol.product_template_id.id not in chosen
        ):
            # add_qty=None is what makes _cart_update remove the line (as the cart page does)
            order._cart_update(
                product_id=line.product_id.id, line_id=line.id, add_qty=None, set_qty=0
            )
        for template, qty in items:
            order._cart_update(product_id=template.product_variant_id.id, set_qty=qty)
        order.write(
            {
                "aguaflash_zip": zip_code,
                "aguaflash_lift": lift,
                "aguaflash_floor": floor if lift == "no" else False,
            }
        )

        if contact_values:
            self._complete_address_values(contact_values, "billing", True, order)
            create_context = clean_context(request.env.context)
            create_context.update({"tracking_disable": True, "no_vat_validation": True})
            partner = (
                request.env["res.partner"]
                .sudo()
                .with_context(create_context)
                .create(contact_values)
            )
            order._update_address(
                partner.id, {"partner_id", "partner_invoice_id", "partner_shipping_id"}
            )
            order.message_unsubscribe(order.website_id.partner_id.ids)

        return {"redirect": "/shop/checkout?try_skip_step=true"}

    def _aguaflash_items(self, mode, lines):
        """Validate the lines sent by the page: [{'id': template id, 'qty': n}]."""
        allowed = {product["tmpl"].id: product for product in _aguaflash_products(mode)}
        items = []
        for line in lines:
            try:
                template_id = int(line.get("id"))
                qty = int(line.get("qty") or 0)
            except (TypeError, ValueError, AttributeError):
                continue
            product = allowed.get(template_id)
            if not product or qty <= 0:
                continue
            items.append((product["tmpl"], min(qty, product["max_qty"])))
        if mode == "plan":
            items = [(template, 1) for template, _qty in items[:1]]
        return items

    def _aguaflash_contact_values(self, contact, zip_code):
        """Address values for a new customer, or an error message."""

        def clean(key):
            return re.sub(r"\s+", " ", str(contact.get(key) or "")).strip()

        name, surname = clean("name"), clean("surname")
        email, phone = clean("email").lower(), clean("phone")
        street, door, city = clean("street"), clean("door"), clean("city")
        digits = re.sub(r"\D", "", phone)
        if len(name) < 2 or len(surname) < 2:
            return "Escribe tu nombre y apellidos."
        if not (len(digits) == 9 or (len(digits) == 11 and digits.startswith("34"))):
            return "Revisa el teléfono."
        if not EMAIL_RE.match(email):
            return "Revisa el correo electrónico."
        if len(street) < 4 or len(city) < 2:
            return "Revisa la dirección."
        spain = request.env.ref("base.es")
        state = request.env["res.country.state"].sudo().search(
            [("country_id", "=", spain.id), ("code", "=", ZIP_STATE_CODES.get(zip_code[:2]))],
            limit=1,
        )
        return {
            "name": f"{name} {surname}",
            "email": email,
            "phone": phone,
            "street": street,
            "street2": door or False,
            "city": city,
            "zip": zip_code,
            "country_id": spain.id,
            "state_id": state.id or False,
        }
