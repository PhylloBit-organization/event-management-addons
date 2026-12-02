from odoo import api, fields, models


class HrContract(models.Model):
    _inherit = "hr.contract"

    pts_rate_source = fields.Selection(
        selection=[
            ("contract", "Contract"),
            ("project", "Project / Event"),
        ],
        string="Hourly Rate Source",
        required=True,
        default="contract",
        tracking=True,
        help="Where the gross hourly rate used to settle timesheet hours comes "
        "from:\n"
        "- Contract: the hourly wage defined on this contract.\n"
        "- Project / Event: the rate of the project for the role the employee "
        "worked with, or the project's default rate.",
    )
    pts_hourly_wage = fields.Monetary(
        aggregator=None,
        string="Gross Hourly Wage",
        currency_field="currency_id",
        tracking=True,
        help="Gross hourly rate used to settle timesheet hours when the rate "
        "source is the contract.",
    )

    @api.onchange("pts_rate_source")
    def _onchange_pts_rate_source(self):
        if self.pts_rate_source != "contract":
            self.pts_hourly_wage = 0.0
