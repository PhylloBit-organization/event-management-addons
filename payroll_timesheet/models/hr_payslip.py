from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

WORKED_DAYS_CODE = "PTS_HOURS"
INPUT_CODE = "PTS_PAY"
OPEN_STATES = ("draft", "verify")


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    pts_timesheet_line_ids = fields.Many2many(
        comodel_name="account.analytic.line",
        relation="hr_payslip_pts_timesheet_rel",
        column1="payslip_id",
        column2="line_id",
        string="Timesheet Lines",
        copy=False,
        help="Timesheet lines selected to be settled in this payslip.",
    )
    pts_currency_id = fields.Many2one(
        comodel_name="res.currency",
        compute="_compute_pts_currency_id",
    )
    pts_timesheet_hours = fields.Float(
        string="Timesheet Hours",
        compute="_compute_pts_timesheet_totals",
    )
    pts_timesheet_amount = fields.Monetary(
        string="Timesheet Amount",
        currency_field="pts_currency_id",
        compute="_compute_pts_timesheet_totals",
    )
    pts_blocked_line_ids = fields.Many2many(
        comodel_name="account.analytic.line",
        string="Blocked Timesheet Lines",
        compute="_compute_pts_blocked_line_ids",
        help="Approved timesheet lines of the employee that cannot be settled "
        "because their pay rate could not be resolved.",
    )
    pts_blocked_line_count = fields.Integer(
        compute="_compute_pts_blocked_line_ids",
    )

    # ------------------------------------------------------------------
    # Computes and constraints
    # ------------------------------------------------------------------
    @api.depends("company_id")
    def _compute_pts_currency_id(self):
        for payslip in self:
            payslip.pts_currency_id = (
                payslip.company_id.currency_id or self.env.company.currency_id
            )

    @api.depends(
        "pts_timesheet_line_ids.unit_amount", "pts_timesheet_line_ids.pts_pay_amount"
    )
    def _compute_pts_timesheet_totals(self):
        for payslip in self:
            lines = payslip.pts_timesheet_line_ids
            payslip.pts_timesheet_hours = sum(lines.mapped("unit_amount"))
            payslip.pts_timesheet_amount = sum(lines.mapped("pts_pay_amount"))

    @api.depends("employee_id", "company_id", "date_to", "state")
    def _compute_pts_blocked_line_ids(self):
        line_model = self.env["account.analytic.line"]
        for payslip in self:
            blocked = line_model
            if payslip.state in OPEN_STATES and payslip.employee_id and payslip.date_to:
                blocked = line_model.search(
                    payslip._pts_lines_base_domain()
                    + [("pts_payroll_state", "=", "blocked")]
                )
            payslip.pts_blocked_line_ids = blocked
            payslip.pts_blocked_line_count = len(blocked)

    def _pts_get_reference(self):
        """Readable reference for messages: payslips created by code (not
        from the form) may have no name yet."""
        self.ensure_one()
        return self.number or self.name or f"#{self.id}"

    @api.constrains("pts_timesheet_line_ids", "employee_id", "company_id")
    def _check_pts_timesheet_lines(self):
        for payslip in self:
            wrong = payslip.pts_timesheet_line_ids.filtered(
                lambda line, slip=payslip: (
                    line.employee_id != slip.employee_id
                    or line.company_id != slip.company_id
                )
            )
            if wrong:
                raise ValidationError(
                    self.env._(
                        "Payslip %(payslip)s can only settle timesheet lines of "
                        "its own employee and company.",
                        payslip=payslip._pts_get_reference(),
                    )
                )

    # ------------------------------------------------------------------
    # Loading pending hours
    # ------------------------------------------------------------------
    def _pts_lines_base_domain(self):
        self.ensure_one()
        return [
            ("employee_id", "=", self.employee_id.id),
            ("company_id", "=", self.company_id.id),
            ("project_id", "!=", False),
            # No lower bound: pending lines of previous periods are carried.
            ("date", "<=", self.date_to),
        ]

    def _pts_get_pending_lines(self):
        self.ensure_one()
        other_open_payslips = self.search(
            [
                ("id", "not in", self.ids),
                ("employee_id", "=", self.employee_id.id),
                ("state", "in", OPEN_STATES),
            ]
        )
        return self.env["account.analytic.line"].search(
            self._pts_lines_base_domain()
            + [
                ("pts_payroll_state", "=", "pending"),
                ("id", "not in", other_open_payslips.pts_timesheet_line_ids.ids),
            ],
            order="date, id",
        )

    def _pts_retry_blocked_lines(self):
        """Resolve again the rate of the blocked lines of the payslip employee,
        so that fixing a contract or a project rate is enough before loading.

        Only lines whose rate resolution already failed (with a blocking
        reason) are retried. Lines never frozen, e.g. recorded before the
        sheet approval was made optional, still wait for a manual recompute.
        """
        self.ensure_one()
        blocked = self.env["account.analytic.line"].search(
            self._pts_lines_base_domain()
            + [
                ("pts_payroll_state", "=", "blocked"),
                ("pts_block_reason", "!=", False),
            ]
        )
        blocked._pts_freeze_pay_rate()
        return True

    def _pts_load_pending_hours(self):
        for payslip in self:
            if payslip.state not in OPEN_STATES:
                raise UserError(
                    self.env._(
                        "Timesheet hours can only be loaded in draft or waiting "
                        "payslips."
                    )
                )
            if not payslip.employee_id or not payslip.date_to:
                continue
            payslip._pts_retry_blocked_lines()
            payslip.pts_timesheet_line_ids = [
                fields.Command.set(payslip._pts_get_pending_lines().ids)
            ]
        return True

    def action_pts_load_pending_hours(self):
        self._pts_load_pending_hours()
        self._pts_sync_payslip_lines()
        return True

    # ------------------------------------------------------------------
    # Worked days and inputs
    # ------------------------------------------------------------------
    def _pts_get_contract(self):
        self.ensure_one()
        return self.contract_id or self._get_employee_contracts()[:1]

    def _pts_sync_payslip_lines(self):
        """Create or update the PTS_HOURS worked days line and the PTS_PAY
        input of each payslip, without duplicates.

        :return: True if a value changed
        """
        changed = False
        for payslip in self.filtered(lambda p: p.state in OPEN_STATES):
            lines = payslip.pts_timesheet_line_ids
            hours = payslip.pts_timesheet_hours
            amount = payslip.pts_timesheet_amount
            days = len(set(lines.mapped("date")))
            worked = payslip.worked_days_line_ids.filtered(
                lambda w: w.code == WORKED_DAYS_CODE
            )
            inputs = payslip.input_line_ids.filtered(lambda i: i.code == INPUT_CODE)
            contract = payslip._pts_get_contract()
            if not lines and not worked and not inputs:
                continue
            if lines and not contract:
                raise UserError(
                    self.env._(
                        "Payslip %(payslip)s has timesheet hours to settle but "
                        "no contract.",
                        payslip=payslip._pts_get_reference(),
                    )
                )
            worked_vals = {
                "number_of_hours": hours,
                "number_of_days": days,
            }
            if worked:
                if (
                    worked[0].number_of_hours != hours
                    or worked[0].number_of_days != days
                ):
                    worked[0].write(worked_vals)
                    changed = True
                (worked - worked[0]).unlink()
            elif lines:
                worked_vals.update(
                    {
                        "payslip_id": payslip.id,
                        "name": self.env._("Settled timesheet hours"),
                        "code": WORKED_DAYS_CODE,
                        "sequence": 50,
                        "contract_id": contract.id,
                    }
                )
                worked.create(worked_vals)
                changed = True
            if inputs:
                if payslip.pts_currency_id.compare_amounts(inputs[0].amount, amount):
                    inputs[0].amount = amount
                    changed = True
                (inputs - inputs[0]).unlink()
            elif lines:
                inputs.create(
                    {
                        "payslip_id": payslip.id,
                        "name": self.env._("Timesheet hours amount"),
                        "code": INPUT_CODE,
                        "sequence": 50,
                        "amount": amount,
                        "contract_id": contract.id,
                    }
                )
                changed = True
        return changed

    def compute_sheet(self):
        if self.env.context.get("pts_autoload_hours"):
            self.filtered(lambda p: p.state in OPEN_STATES)._pts_load_pending_hours()
        self._pts_sync_payslip_lines()
        return super().compute_sheet()

    def get_lines_dict(self):
        """Name the timesheet hours line in the language of the user.

        OCA ``payroll`` evaluates each rule through ``api.call_kw``, which
        drops the context language, so the line would get the English name
        of the rule. Only the rule of this module is fixed here, and only
        when its code did not set its own name (``result_name``).
        """
        lines_dict = super().get_lines_dict()
        rule = self.env.ref(
            "payroll_timesheet.salary_rule_timesheet_pay", raise_if_not_found=False
        )
        if rule:
            source_name = rule.with_context(lang="en_US").name
            for line in lines_dict.values():
                if (
                    line.get("salary_rule_id") == rule.id
                    and line.get("name") == source_name
                ):
                    line["name"] = rule.name
        return lines_dict

    # ------------------------------------------------------------------
    # Confirmation and cancellation
    # ------------------------------------------------------------------
    def _pts_check_lines_before_done(self):
        _ = self.env._
        for payslip in self:
            lines = payslip.pts_timesheet_line_ids
            already_paid = lines.filtered("pts_payslip_id")
            if already_paid:
                raise UserError(
                    _(
                        "Payslip %(payslip)s cannot be confirmed: these timesheet "
                        "lines are already settled in another payslip:\n%(lines)s",
                        payslip=payslip._pts_get_reference(),
                        lines="\n".join(
                            f"- {line.date} {line.project_id.name} "
                            f"({line.unit_amount} h) -> "
                            f"{line.pts_payslip_id._pts_get_reference()}"
                            for line in already_paid
                        ),
                    )
                )
            not_pending = lines.filtered(
                lambda line: line.pts_payroll_state != "pending"
            )
            if not_pending:
                raise UserError(
                    _(
                        "Payslip %(payslip)s cannot be confirmed: these timesheet "
                        "lines are no longer pending:\n%(lines)s",
                        payslip=payslip._pts_get_reference(),
                        lines="\n".join(
                            f"- {line.date} {line.project_id.name} "
                            f"({line.unit_amount} h)"
                            for line in not_pending
                        ),
                    )
                )

    def action_payslip_done(self):
        self._pts_check_lines_before_done()
        if self._pts_sync_payslip_lines() and (
            self.env.context.get("without_compute_sheet")
            or any(self.mapped("prevent_compute_on_confirm"))
        ):
            raise UserError(
                self.env._(
                    "The settled timesheet hours changed since the payslip was "
                    "computed. Compute the payslip again before confirming it."
                )
            )
        res = super().action_payslip_done()
        for payslip in self.filtered(lambda p: p.state == "done"):
            payslip.pts_timesheet_line_ids._pts_set_payslip(payslip)
        return res

    def _pts_release_lines(self):
        lines = self.env["account.analytic.line"].search(
            [("pts_payslip_id", "in", self.ids)]
        )
        lines._pts_set_payslip(False)

    def action_payslip_cancel(self):
        res = super().action_payslip_cancel()
        self._pts_release_lines()
        return res

    def action_payslip_draft(self):
        res = super().action_payslip_draft()
        self._pts_release_lines()
        return res
