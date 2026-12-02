from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = "project.project"

    # Restricted to payroll users: employees logging hours must not see rates.
    # copy=False because restricted fields cannot be read by every user who
    # may duplicate a project; they are copied explicitly in copy().
    pts_default_hourly_rate = fields.Monetary(
        aggregator=None,
        string="Default Staff Hourly Rate",
        currency_field="currency_id",
        groups="payroll.group_payroll_user",
        copy=False,
        help="Gross hourly rate used for employees paid by project when there "
        "is no specific rate for their role.",
    )
    pts_rate_ids = fields.One2many(
        comodel_name="project.payroll.rate",
        inverse_name="project_id",
        string="Staff Rates by Role",
        groups="payroll.group_payroll_user",
        copy=False,
    )

    def copy(self, default=None):
        new_projects = super().copy(default=default)
        # sudo: payroll rate fields are hidden from non-payroll users, but a
        # duplicated project must keep the rates of its source project. Only
        # the source project's own configuration is copied to the new project.
        for source, new in zip(self.sudo(), new_projects.sudo(), strict=True):
            new.pts_default_hourly_rate = source.pts_default_hourly_rate
            for rate in source.pts_rate_ids:
                rate.copy({"project_id": new.id})
        return new_projects
