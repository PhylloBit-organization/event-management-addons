from odoo import models


class HrPayslipEmployees(models.TransientModel):
    _inherit = "hr.payslip.employees"

    def compute_sheet(self):
        # Payslips generated from a batch load the pending timesheet hours of
        # their employee before being computed.
        return super(
            HrPayslipEmployees, self.with_context(pts_autoload_hours=True)
        ).compute_sheet()
