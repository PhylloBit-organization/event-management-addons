# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _update_invoice_state(self, invoice_state):
        # «Facturar desde albarán» marks every move of the transfer; a section
        # or note would become an invoice line without product.
        return super(StockMove, self._without_display())._update_invoice_state(invoice_state)

    def _get_price_unit_invoice(self, inv_type, partner, qty=1):
        # The wizard prices every move of the transfers when it groups them by
        # partner (``get_partner_sum``), before keeping the ones to invoice:
        # without product, ``product.ensure_one()`` raises. Sections and notes
        # are worth nothing.
        products = self._without_display()
        if not products:
            return 0.0
        return super(StockMove, products)._get_price_unit_invoice(inv_type, partner, qty=qty)
