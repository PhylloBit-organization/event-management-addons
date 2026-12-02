from odoo import models
from odoo.exceptions import UserError


class HrTimesheetSheet(models.Model):
    _inherit = "hr_timesheet.sheet"

    def _pts_get_lines(self):
        return self.env["account.analytic.line"].search(
            [("sheet_id", "in", self.ids), ("project_id", "!=", False)]
        )

    def _pts_get_approval_lines(self):
        """Lines whose rate depends on the sheet approval. In companies that
        do not require approved timesheets the rate is kept up to date when
        the lines change, so approving or reopening the sheet leaves it."""
        return self._pts_get_lines().filtered(
            lambda line: line._pts_requires_approval()
        )

    def action_timesheet_done(self):
        res = super().action_timesheet_done()
        self._pts_get_approval_lines()._pts_freeze_pay_rate()
        return res

    def action_timesheet_draft(self):
        # sudo: the reviewer may not be a payroll user; only the settlement
        # link of this sheet's lines is read.
        paid_lines = self._pts_get_lines().sudo().filtered("pts_payslip_id")
        if paid_lines:
            raise UserError(
                self.env._(
                    "This timesheet sheet cannot be reopened because some of "
                    "its lines are already settled in payslips: %(payslips)s",
                    payslips=", ".join(
                        payslip._pts_get_reference()
                        for payslip in paid_lines.pts_payslip_id
                    ),
                )
            )
        res = super().action_timesheet_draft()
        self._pts_get_approval_lines()._pts_unfreeze_pay_rate()
        return res
