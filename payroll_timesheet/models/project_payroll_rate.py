from odoo import api, fields, models


class ProjectPayrollRate(models.Model):
    _name = "project.payroll.rate"
    _description = "Project Staff Hourly Rate"
    _order = "project_id, job_id"
    _check_company_auto = True

    project_id = fields.Many2one(
        comodel_name="project.project",
        required=True,
        ondelete="cascade",
        index=True,
    )
    job_id = fields.Many2one(
        comodel_name="hr.job",
        string="Role",
        required=True,
        ondelete="restrict",
        check_company=True,
    )
    hourly_rate = fields.Monetary(
        string="Gross Hourly Rate",
        currency_field="currency_id",
        required=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        related="project_id.company_id",
        store=True,
        index=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        compute="_compute_currency_id",
    )

    _sql_constraints = [
        (
            "project_job_uniq",
            "unique(project_id, job_id)",
            "There is already a rate for this role in this project.",
        ),
        (
            "hourly_rate_positive",
            "CHECK(hourly_rate > 0)",
            "The hourly rate must be greater than zero.",
        ),
    ]

    @api.depends("project_id.currency_id", "company_id")
    def _compute_currency_id(self):
        for rate in self:
            rate.currency_id = (
                rate.project_id.currency_id
                or rate.company_id.currency_id
                or self.env.company.currency_id
            )

    @api.depends("project_id", "job_id")
    def _compute_display_name(self):
        for rate in self:
            rate.display_name = f"{rate.project_id.name} / {rate.job_id.name}"
