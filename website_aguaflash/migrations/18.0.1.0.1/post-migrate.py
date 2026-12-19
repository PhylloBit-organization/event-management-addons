from odoo import SUPERUSER_ID, api

from odoo.addons.website_aguaflash.hooks import website_phone


def migrate(cr, version):
    """New field «Teléfono en la web»: take it from what the website already shows."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    for website in env["website"].search(
        [("aguaflash_design", "=", True), ("aguaflash_phone", "=", False)]
    ):
        website.aguaflash_phone = website_phone(env, website) or False
