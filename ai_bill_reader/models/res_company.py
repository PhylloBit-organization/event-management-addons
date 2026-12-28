from odoo import fields, models

from .account_move import LINE_MODES


class ResCompany(models.Model):
    _inherit = "res.company"

    ai_reader_auto = fields.Boolean(
        string="Read Bills with AI",
        default=True,
        help="Read the PDF of the vendor bills with AI when they are uploaded, "
        "dropped on the chatter or received by email.",
    )
    ai_reader_line_mode = fields.Selection(
        selection=LINE_MODES,
        string="Bill Lines",
        default="detail",
        help="Default for the suppliers that have none: one line per item of the "
        "invoice, or one line per tax rate. Each supplier keeps the one used on "
        "its last bill.",
    )
    ai_reader_create_partner = fields.Boolean(
        string="Create New Suppliers",
        default=True,
        help="Create the contact of a supplier that is not in the database, with "
        "the data of its invoice.",
    )
    ai_reader_monthly_limit = fields.Integer(
        string="Monthly Limit",
        default=0,
        help="Most documents read with AI per month in this company (0: no limit).",
    )

    def _ai_reader_month_usage(self):
        """``(documents, dollars)`` read this month by the company."""
        self.ensure_one()
        start = fields.Date.today().replace(day=1)
        groups = (
            self.env["ai.bill.reader.usage"]
            .sudo()
            ._read_group(
                [("company_id", "=", self.id), ("create_date", ">=", start)],
                groupby=["pass_number"],
                aggregates=["__count", "cost:sum"],
            )
        )
        documents = sum(count for number, count, _cost in groups if number == 1)
        cost = sum(cost for _number, _count, cost in groups)
        return documents, cost
