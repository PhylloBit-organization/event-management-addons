# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models


class StockInvoiceOnshipping(models.TransientModel):
    _inherit = "stock.invoice.onshipping"

    def _group_moves(self, moves):
        # Sections and notes never become invoice lines, even if an import or
        # a direct write left them «A facturar».
        return super()._group_moves(moves._without_display())
