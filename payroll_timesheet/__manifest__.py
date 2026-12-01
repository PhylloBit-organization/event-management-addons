{
    "name": "Payroll Timesheet Settlement",
    "summary": "Settle approved timesheet hours in OCA payroll payslips "
    "with contract or project/role hourly rates and pending-hours control",
    "version": "18.0.1.0.0",
    "category": "Payroll",
    "license": "LGPL-3",
    "author": "andressmmc",
    "depends": [
        "payroll",
        "hr_contract",
        "hr_timesheet",
        "hr_timesheet_sheet",
        "project",
    ],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/payroll_data.xml",
        "views/hr_contract_views.xml",
        "views/project_views.xml",
        "views/account_analytic_line_views.xml",
        "views/hr_payslip_views.xml",
        "views/menus.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
