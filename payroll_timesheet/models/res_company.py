from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    pts_require_sheet_approval = fields.Boolean(
        string="Settle Only Approved Timesheets",
        default=True,
        help="If enabled, only timesheet lines of approved timesheet sheets are "
        "settled, and their pay rate is frozen when the sheet is approved.\n"
        "If disabled, every timesheet line with a project can be settled: its "
        "pay rate is resolved when the line is recorded and refreshed when the "
        "line changes, until it is paid.",
    )
