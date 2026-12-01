from odoo import models
from odoo.exceptions import UserError


class HrTimesheetSheet(models.Model):
    _inherit = "hr_timesheet.sheet"

    def _pts_get_lines(self):
        return self.env["account.analytic.line"].search(
            [("sheet_id", "in", self.ids), ("project_id", "!=", False)]
        )

    def action_timesheet_done(self):
        res = super().action_timesheet_done()
        self._pts_get_lines()._pts_freeze_pay_rate()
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
                        paid_lines.mapped("pts_payslip_id.display_name")
                    ),
                )
            )
        res = super().action_timesheet_draft()
        self._pts_get_lines()._pts_unfreeze_pay_rate()
        return res
