from odoo import fields, models

from .account_move import LINE_MODES


class ResPartner(models.Model):
    _inherit = "res.partner"

    ai_reader_line_mode = fields.Selection(
        selection=LINE_MODES,
        string="Bill Lines (AI)",
        help="How the AI reader fills this supplier's bills; it remembers the one "
        "used on the last bill.",
    )
    ai_reader_hints = fields.Text(
        string="Notes for the AI Reader",
        help="What the AI should know about this supplier's invoices, for example "
        "«The invoice number is the one after 'Doc. nº'». Used when the bill "
        "already has this supplier (email alias, «Read again»).",
    )
