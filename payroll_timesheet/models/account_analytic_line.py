from odoo import api, fields, models
from odoo.exceptions import UserError

PAYROLL_STATES = [
    ("not_approved", "Not Approved"),
    ("blocked", "Blocked"),
    ("pending", "Pending"),
    ("paid", "Paid"),
]

RATE_ORIGINS = [
    ("contract", "Contract"),
    ("project_job", "Project + Role"),
    ("project_default", "Project (default)"),
]

PAYROLL_GROUP = "payroll.group_payroll_user"


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    pts_job_id = fields.Many2one(
        comodel_name="hr.job",
        string="Role",
        compute="_compute_pts_job_id",
        store=True,
        readonly=False,
        precompute=True,
        help="Role the employee worked with. Used to pick the project rate.",
    )
    pts_pay_rate = fields.Monetary(
        aggregator=None,
        string="Pay Rate",
        currency_field="currency_id",
        readonly=True,
        copy=False,
        groups=PAYROLL_GROUP,
        help="Gross hourly rate frozen when the timesheet sheet was approved, "
        "or when the line was recorded if the company does not require "
        "approved timesheets.",
    )
    pts_pay_amount = fields.Monetary(
        string="Pay Amount",
        currency_field="currency_id",
        readonly=True,
        copy=False,
        groups=PAYROLL_GROUP,
    )
    pts_rate_origin = fields.Selection(
        selection=RATE_ORIGINS,
        string="Rate Origin",
        readonly=True,
        copy=False,
        groups=PAYROLL_GROUP,
    )
    pts_payslip_id = fields.Many2one(
        comodel_name="hr.payslip",
        string="Settled in Payslip",
        readonly=True,
        copy=False,
        index="btree_not_null",
        ondelete="restrict",
        groups=PAYROLL_GROUP,
    )
    pts_payroll_state = fields.Selection(
        selection=PAYROLL_STATES,
        string="Payroll Status",
        compute="_compute_pts_payroll_state",
        store=True,
        index=True,
        copy=False,
        groups=PAYROLL_GROUP,
    )
    pts_block_reason = fields.Char(
        string="Blocking Reason",
        readonly=True,
        copy=False,
        groups=PAYROLL_GROUP,
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends("employee_id")
    def _compute_pts_job_id(self):
        for line in self:
            line.pts_job_id = line.employee_id.job_id

    @api.depends(
        "project_id",
        "employee_id",
        "sheet_id.state",
        "company_id.pts_require_sheet_approval",
        "pts_payslip_id",
        "pts_rate_origin",
        "pts_block_reason",
    )
    def _compute_pts_payroll_state(self):
        for line in self:
            if not line.project_id or not line.employee_id:
                line.pts_payroll_state = False
            elif line.pts_payslip_id:
                line.pts_payroll_state = "paid"
            elif line._pts_requires_approval() and line.sheet_id.state != "done":
                line.pts_payroll_state = "not_approved"
            elif line.pts_rate_origin and not line.pts_block_reason:
                line.pts_payroll_state = "pending"
            else:
                # Without a resolved rate: blocked, or recorded before this
                # module was installed (or before approval was made optional)
                # and never frozen.
                line.pts_payroll_state = "blocked"

    def _pts_requires_approval(self):
        """Whether the line is settled only once its timesheet sheet is
        approved (company setting)."""
        self.ensure_one()
        return self.company_id.pts_require_sheet_approval

    # ------------------------------------------------------------------
    # Rate resolution and freezing
    # ------------------------------------------------------------------
    def _pts_get_contract(self, states=("open", "close")):
        """Return the employee contract running on the line date, restricted
        to the company of the line.

        :param states: contract states to look for; by default running or
            expired contracts, the only ones that give a pay rate.
        """
        self.ensure_one()
        contracts = self.employee_id._get_contracts(
            self.date, self.date, states=list(states)
        )
        return contracts.filtered(lambda c: c.company_id == self.company_id)[:1]

    def _pts_resolve_pay_rate(self):
        """Resolve the gross hourly rate of a timesheet line.

        Never raises: a line that cannot be resolved returns a blocking
        reason, so that the approval of the whole sheet is not interrupted.

        :return: tuple ``(rate, origin, block_reason)``
        """
        self.ensure_one()
        _ = self.env._
        contract = self._pts_get_contract()
        if not contract:
            draft = self._pts_get_contract(states=["draft"])
            if draft:
                return (
                    0.0,
                    False,
                    _(
                        "Contract %(contract)s is still New: set it to Running",
                        contract=draft.display_name,
                    ),
                )
            return 0.0, False, _("No running contract on the line date")
        if contract.pts_rate_source == "contract":
            if contract.pts_hourly_wage <= 0:
                return 0.0, False, _("The contract has no hourly wage")
            return contract.pts_hourly_wage, "contract", False
        project = self.project_id
        job = self.pts_job_id or self.employee_id.job_id
        rate = job and project.pts_rate_ids.filtered(lambda r: r.job_id == job)[:1]
        if rate:
            return rate.hourly_rate, "project_job", False
        if project.pts_default_hourly_rate > 0:
            return project.pts_default_hourly_rate, "project_default", False
        return (
            0.0,
            False,
            _(
                "Project %(project)s has no rate for role %(role)s",
                project=project.display_name,
                role=job.display_name if job else _("(no role)"),
            ),
        )

    def _pts_freeze_pay_rate(self):
        """Resolve and store the pay rate of the unpaid timesheet lines."""
        # sudo: pay fields are restricted to payroll users, but freezing is
        # triggered by the sheet reviewer, who may not be one. Only the lines
        # in self are touched, and contracts are filtered by the line company.
        lines = self.sudo().filtered(
            lambda line: (
                line.project_id and line.employee_id and not line.pts_payslip_id
            )
        )
        batches = {}
        for line in lines:
            rate, origin, reason = line._pts_resolve_pay_rate()
            amount = line.currency_id.round(line.unit_amount * rate) if rate else 0.0
            key = (rate, amount, origin or False, reason or False)
            batches.setdefault(key, []).append(line.id)
        lines = lines.with_context(pts_allow_refreeze=True)
        for (rate, amount, origin, reason), ids in batches.items():
            lines.browse(ids).write(
                {
                    "pts_pay_rate": rate,
                    "pts_pay_amount": amount,
                    "pts_rate_origin": origin,
                    "pts_block_reason": reason,
                }
            )
        return True

    def _pts_auto_freeze_pay_rate(self):
        """Keep the rate of the unpaid lines up to date when the company does
        not require approved timesheets: resolved when the line is recorded,
        and again whenever it changes."""
        lines = self.filtered(lambda line: not line._pts_requires_approval())
        lines.filtered("project_id")._pts_freeze_pay_rate()
        # A line moved out of any project is no longer settled.
        lines.filtered(
            lambda line: not line.project_id and line.sudo().pts_rate_origin
        )._pts_unfreeze_pay_rate()
        return True

    def _pts_unfreeze_pay_rate(self):
        """Clear the frozen rate of the unpaid lines (sheet reopened)."""
        # sudo: see _pts_freeze_pay_rate
        lines = self.sudo().filtered(lambda line: not line.pts_payslip_id)
        lines.with_context(pts_allow_refreeze=True).write(
            {
                "pts_pay_rate": 0.0,
                "pts_pay_amount": 0.0,
                "pts_rate_origin": False,
                "pts_block_reason": False,
            }
        )
        return True

    def _pts_set_payslip(self, payslip):
        """Link the lines to the payslip that settles them, or release them
        when ``payslip`` is False."""
        # sudo: payroll users may not have write access on every timesheet
        # line by record rules; only the settlement link is written, on lines
        # already validated against the payslip employee and company.
        self.sudo().with_context(pts_allow_refreeze=True).write(
            {"pts_payslip_id": payslip.id if payslip else False}
        )
        return True

    def action_pts_recompute_pay_rate(self):
        """Refreeze blocked or pending lines, e.g. after adding a missing
        rate."""
        if not self.env.user.has_group("payroll.group_payroll_manager"):
            raise UserError(
                self.env._("Only payroll managers can recompute pay rates.")
            )
        lines = self.filtered(
            lambda line: line.pts_payroll_state in ("blocked", "pending")
        )
        lines._pts_freeze_pay_rate()
        return True

    # ------------------------------------------------------------------
    # Protection
    # ------------------------------------------------------------------
    @api.model
    def _pts_get_protected_fields(self):
        return {
            "unit_amount",
            "date",
            "employee_id",
            "project_id",
            "task_id",
            "pts_job_id",
        }

    def _pts_check_protected(self, unlink=False):
        _ = self.env._
        allow_frozen = self.env.context.get("pts_allow_refreeze")
        # sudo: read the restricted payroll fields to protect the line,
        # whoever the user editing it is.
        for line in self.sudo():
            if line.pts_payslip_id:
                if unlink:
                    msg = _(
                        "The timesheet line of %(employee)s on %(date)s is "
                        "settled in payslip %(payslip)s and cannot be deleted.",
                        employee=line.employee_id.name,
                        date=line.date,
                        payslip=line.pts_payslip_id._pts_get_reference(),
                    )
                else:
                    msg = _(
                        "The timesheet line of %(employee)s on %(date)s is "
                        "settled in payslip %(payslip)s and cannot be modified.",
                        employee=line.employee_id.name,
                        date=line.date,
                        payslip=line.pts_payslip_id._pts_get_reference(),
                    )
                raise UserError(msg)
            # A frozen rate locks the line only while its approved sheet does;
            # without required approval the rate is refreshed instead.
            if (
                line.pts_rate_origin
                and not allow_frozen
                and line._pts_requires_approval()
                and line.sheet_id.state == "done"
            ):
                raise UserError(
                    _(
                        "The timesheet line of %(employee)s on %(date)s has a "
                        "frozen pay rate. Reopen its timesheet sheet before "
                        "changing or deleting it.",
                        employee=line.employee_id.name,
                        date=line.date,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._pts_auto_freeze_pay_rate()
        return lines

    def write(self, vals):
        rate_fields_changed = bool(self._pts_get_protected_fields() & set(vals))
        if rate_fields_changed:
            self._pts_check_protected()
        res = super().write(vals)
        if rate_fields_changed and not self.env.context.get("pts_allow_refreeze"):
            self._pts_auto_freeze_pay_rate()
        return res

    def unlink(self):
        self._pts_check_protected(unlink=True)
        return super().unlink()
