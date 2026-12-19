from odoo import SUPERUSER_ID, api

from odoo.addons.website_aguaflash.models.website import DELIVERY_ZIPS


def migrate(cr, version):
    """Delivery area: the client's list of postal codes instead of the whole province.

    Only websites still on the old default («03») or empty change; a list someone
    already wrote by hand stays.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    for website in env["website"].search([("aguaflash_design", "=", True)]):
        if (website.aguaflash_zip_prefixes or "").strip() in ("", "03"):
            website.aguaflash_zip_prefixes = DELIVERY_ZIPS
