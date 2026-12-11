from datetime import date

from odoo.exceptions import UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPayrollTimesheet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.Line = cls.env["account.analytic.line"]
        cls.Sheet = cls.env["hr_timesheet.sheet"]
        cls.Payslip = cls.env["hr.payslip"]

        cls.company_a = cls.env["res.company"].create({"name": "PTS Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "PTS Company B"})
        cls.env.user.company_ids |= cls.company_a | cls.company_b

        # The sheet reviewer (current user) must be linked to an employee.
        if not cls.env["hr.employee"].search([("user_id", "=", cls.env.uid)]):
            cls.env["hr.employee"].create(
                {"name": "PTS Reviewer", "user_id": cls.env.uid}
            )

        cls.job_monitor = cls.env["hr.job"].create(
            {"name": "PTS Monitor", "company_id": False}
        )
        cls.job_coordinator = cls.env["hr.job"].create(
            {"name": "PTS Coordinator", "company_id": False}
        )
        cls.job_rigger = cls.env["hr.job"].create(
            {"name": "PTS Rigger", "company_id": False}
        )

        cls.emp_contract = cls._create_employee("Hourly Contract", cls.company_a)
        cls.emp_project = cls._create_employee(
            "Event Staff", cls.company_a, job=cls.job_monitor
        )
        cls.emp_b = cls._create_employee("Company B Staff", cls.company_b)

        cls.project_a = cls.env["project.project"].create(
            {
                "name": "PTS Event A",
                "company_id": cls.company_a.id,
                "allow_timesheets": True,
                "pts_rate_ids": [
                    (0, 0, {"job_id": cls.job_monitor.id, "hourly_rate": 12.0}),
                    (0, 0, {"job_id": cls.job_coordinator.id, "hourly_rate": 15.0}),
                ],
            }
        )
        cls.project_b = cls.env["project.project"].create(
            {
                "name": "PTS Event B",
                "company_id": cls.company_b.id,
                "allow_timesheets": True,
            }
        )

        cls.rule = cls.env.ref("payroll_timesheet.salary_rule_timesheet_pay")
        cls.structure = cls.env["hr.payroll.structure"].create(
            {
                "name": "PTS Hourly Staff",
                "code": "PTSHS",
                "company_id": cls.company_a.id,
                "rule_ids": [(6, 0, cls.rule.ids)],
            }
        )
        cls.structure_b = cls.env["hr.payroll.structure"].create(
            {
                "name": "PTS Hourly Staff B",
                "code": "PTSHSB",
                "company_id": cls.company_b.id,
                "rule_ids": [(6, 0, cls.rule.ids)],
            }
        )

        cls.contract_hourly = cls._create_contract(
            cls.emp_contract, cls.company_a, "contract", 10.0
        )
        cls.contract_project = cls._create_contract(
            cls.emp_project, cls.company_a, "project"
        )
        cls.contract_b = cls._create_contract(
            cls.emp_b, cls.company_b, "contract", 20.0, structure=cls.structure_b
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @classmethod
    def _create_employee(cls, name, company, job=None):
        user = new_test_user(
            cls.env,
            login=f"pts_{name.lower().replace(' ', '_')}",
            groups="base.group_user,hr_timesheet.group_hr_timesheet_user",
            company_id=company.id,
            company_ids=[(6, 0, company.ids)],
        )
        return cls.env["hr.employee"].create(
            {
                "name": name,
                "user_id": user.id,
                "company_id": company.id,
                "job_id": job.id if job else False,
            }
        )

    @classmethod
    def _create_contract(cls, employee, company, source, wage=0.0, structure=None):
        return cls.env["hr.contract"].create(
            {
                "name": f"Contract {employee.name}",
                "employee_id": employee.id,
                "company_id": company.id,
                "date_start": date(2020, 1, 1),
                "wage": 0.0,
                "state": "open",
                "struct_id": (structure or cls.structure).id,
                "pts_rate_source": source,
                "pts_hourly_wage": wage,
            }
        )

    def _approved_lines(self, employee, project, day_hours, job=None, sheet_dates=None):
        """Create an approved sheet with one line per (date, hours)."""
        start, end = sheet_dates or (
            min(d for d, _h in day_hours),
            max(d for d, _h in day_hours),
        )
        sheet = self.Sheet.create(
            {
                "employee_id": employee.id,
                "company_id": project.company_id.id,
                "date_start": start,
                "date_end": end,
            }
        )
        vals = []
        for day, hours in day_hours:
            line_vals = {
                "name": "Work",
                "project_id": project.id,
                "employee_id": employee.id,
                "date": day,
                "unit_amount": hours,
            }
            if job:
                line_vals["pts_job_id"] = job.id
            vals.append(line_vals)
        lines = self.Line.create(vals)
        self.assertEqual(lines.sheet_id, sheet)
        sheet.action_timesheet_confirm()
        sheet.action_timesheet_done()
        return sheet, lines

    def _payslip(self, employee, date_from, date_to, contract=None):
        contract = contract or self.env["hr.contract"].search(
            [("employee_id", "=", employee.id)], limit=1
        )
        return self.Payslip.create(
            {
                "employee_id": employee.id,
                "contract_id": contract.id,
                "struct_id": contract.struct_id.id,
                "company_id": contract.company_id.id,
                "date_from": date_from,
                "date_to": date_to,
            }
        )

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------
    def test_01_contract_rate(self):
        _sheet, lines = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        self.assertEqual(lines.pts_pay_rate, 10.0)
        self.assertEqual(lines.pts_pay_amount, 40.0)
        self.assertEqual(lines.pts_rate_origin, "contract")
        self.assertEqual(lines.pts_payroll_state, "pending")

    def test_02_project_job_rate(self):
        _sheet, lines = self._approved_lines(
            self.emp_project,
            self.project_a,
            [(date(2025, 3, 3), 5.0)],
            job=self.job_coordinator,
        )
        self.assertEqual(lines.pts_pay_rate, 15.0)
        self.assertEqual(lines.pts_pay_amount, 75.0)
        self.assertEqual(lines.pts_rate_origin, "project_job")

    def test_03_project_default_rate(self):
        self.project_a.pts_default_hourly_rate = 9.0
        _sheet, lines = self._approved_lines(
            self.emp_project,
            self.project_a,
            [(date(2025, 3, 3), 2.0)],
            job=self.job_rigger,
        )
        self.assertEqual(lines.pts_pay_rate, 9.0)
        self.assertEqual(lines.pts_rate_origin, "project_default")

    def test_04_blocked_without_rate(self):
        sheet, lines = self._approved_lines(
            self.emp_project,
            self.project_a,
            [(date(2025, 3, 3), 2.0), (date(2025, 3, 4), 3.0)],
            job=self.job_rigger,
        )
        self.assertEqual(sheet.state, "done")
        self.assertEqual(set(lines.mapped("pts_payroll_state")), {"blocked"})
        self.assertTrue(all(lines.mapped("pts_block_reason")))
        # Fix the missing rate and recompute
        self.env["project.payroll.rate"].create(
            {
                "project_id": self.project_a.id,
                "job_id": self.job_rigger.id,
                "hourly_rate": 11.0,
            }
        )
        lines.action_pts_recompute_pay_rate()
        self.assertEqual(set(lines.mapped("pts_payroll_state")), {"pending"})
        self.assertFalse(any(lines.mapped("pts_block_reason")))
        self.assertEqual(sum(lines.mapped("pts_pay_amount")), 55.0)

    def test_05_rate_change_keeps_frozen_rate(self):
        _sheet, lines = self._approved_lines(
            self.emp_project, self.project_a, [(date(2025, 3, 3), 2.0)]
        )
        self.assertEqual(lines.pts_pay_rate, 12.0)
        self.project_a.pts_rate_ids.filtered(
            lambda r: r.job_id == self.job_monitor
        ).hourly_rate = 50.0
        self.assertEqual(lines.pts_pay_rate, 12.0)
        self.assertEqual(lines.pts_pay_amount, 24.0)

    def test_06_load_includes_previous_periods(self):
        _s1, old = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 1, 15), 3.0)]
        )
        _s2, new = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 2, 10), 2.0)]
        )
        payslip = self._payslip(self.emp_contract, date(2025, 2, 1), date(2025, 2, 28))
        payslip.action_pts_load_pending_hours()
        self.assertEqual(payslip.pts_timesheet_line_ids, old | new)
        self.assertEqual(payslip.pts_timesheet_hours, 5.0)
        self.assertEqual(payslip.pts_timesheet_amount, 50.0)

    def test_07_partial_settlement(self):
        _sheet, lines = self._approved_lines(
            self.emp_contract,
            self.project_a,
            [(date(2025, 3, 3), 4.0), (date(2025, 3, 4), 6.0)],
        )
        payslip = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        kept, removed = lines[0], lines[1]
        payslip.pts_timesheet_line_ids = [(3, removed.id)]
        payslip.compute_sheet()
        payslip.action_payslip_done()
        self.assertEqual(kept.pts_payroll_state, "paid")
        self.assertEqual(removed.pts_payroll_state, "pending")
        self.assertFalse(removed.pts_payslip_id)

    def test_08_paid_lines_are_locked(self):
        _sheet, lines = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        payslip = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        payslip.compute_sheet()
        payslip.action_payslip_done()
        self.assertEqual(lines.pts_payroll_state, "paid")
        self.assertEqual(lines.pts_payslip_id, payslip)
        with self.assertRaises(UserError):
            lines.with_context(skip_check_state=True).write({"unit_amount": 1.0})
        with self.assertRaises(UserError):
            lines.with_context(skip_check_state=True).unlink()

    def test_09_cancel_releases_lines(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "payroll.allow_cancel_payslips", True
        )
        _sheet, lines = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        payslip = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        payslip.compute_sheet()
        payslip.action_payslip_done()
        self.assertEqual(lines.pts_payroll_state, "paid")
        payslip.invalidate_recordset(["allow_cancel_payslips"])
        payslip.action_payslip_cancel()
        self.assertEqual(payslip.state, "cancel")
        self.assertEqual(lines.pts_payroll_state, "pending")
        self.assertFalse(lines.pts_payslip_id)
        self.assertEqual(lines.pts_pay_rate, 10.0)

    def test_10_same_line_in_two_draft_payslips(self):
        _sheet, lines = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        slip_1 = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        slip_2 = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        slip_1.action_pts_load_pending_hours()
        # The loader skips lines already selected in another open payslip...
        slip_2.action_pts_load_pending_hours()
        self.assertFalse(slip_2.pts_timesheet_line_ids)
        # ...but a manual selection is still possible and must be caught.
        slip_2.pts_timesheet_line_ids = [(6, 0, lines.ids)]
        slip_1.compute_sheet()
        slip_1.action_payslip_done()
        slip_2.compute_sheet()
        with self.assertRaises(UserError):
            slip_2.action_payslip_done()

    def test_11_multi_company(self):
        _s_a, lines_a = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        _s_b, lines_b = self._approved_lines(
            self.emp_b, self.project_b, [(date(2025, 3, 3), 4.0)]
        )
        self.assertEqual(lines_b.pts_payroll_state, "pending")
        payslip = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        self.assertEqual(payslip.pts_timesheet_line_ids, lines_a)
        self.assertNotIn(lines_b, payslip.pts_timesheet_line_ids)

    def test_12_reopen_sheet_with_paid_lines(self):
        sheet, lines = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        payslip = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        payslip.compute_sheet()
        payslip.action_payslip_done()
        with self.assertRaises(UserError):
            sheet.action_timesheet_draft()
        self.assertEqual(lines.pts_payroll_state, "paid")

    def test_12b_reopen_sheet_unfreezes_unpaid_lines(self):
        sheet, lines = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        sheet.action_timesheet_draft()
        self.assertEqual(lines.pts_payroll_state, "not_approved")
        self.assertFalse(lines.pts_rate_origin)
        self.assertEqual(lines.pts_pay_rate, 0.0)

    def test_13_salary_rule_amount(self):
        _sheet, lines = self._approved_lines(
            self.emp_project,
            self.project_a,
            [(date(2025, 3, 3), 4.0), (date(2025, 3, 3), 1.5), (date(2025, 3, 5), 2.0)],
        )
        payslip = self._payslip(self.emp_project, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        payslip.compute_sheet()
        # Recomputing does not duplicate the worked days line or the input
        payslip.compute_sheet()
        expected = sum(lines.mapped("pts_pay_amount"))
        self.assertEqual(expected, 90.0)
        worked = payslip.worked_days_line_ids.filtered(lambda w: w.code == "PTS_HOURS")
        inputs = payslip.input_line_ids.filtered(lambda i: i.code == "PTS_PAY")
        self.assertEqual(len(worked), 1)
        self.assertEqual(len(inputs), 1)
        self.assertEqual(worked.number_of_hours, 7.5)
        self.assertEqual(worked.number_of_days, 2)
        self.assertEqual(inputs.amount, expected)
        self.assertEqual(payslip.get_salary_line_total("PTS_PAY"), expected)

    def test_14_batch_loads_pending_hours(self):
        _sheet, lines = self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        run = self.env["hr.payslip.run"].create(
            {
                "name": "PTS batch",
                "date_start": date(2025, 3, 1),
                "date_end": date(2025, 3, 31),
            }
        )
        wizard = self.env["hr.payslip.employees"].create(
            {"employee_ids": [(6, 0, self.emp_contract.ids)]}
        )
        wizard.with_context(active_id=run.id).compute_sheet()
        payslip = run.slip_ids
        self.assertEqual(payslip.pts_timesheet_line_ids, lines)
        self.assertEqual(payslip.get_salary_line_total("PTS_PAY"), 40.0)

    # ------------------------------------------------------------------
    # Companies that do not require approved timesheets
    # ------------------------------------------------------------------
    def _line(self, employee, project, day, hours, job=None):
        vals = {
            "name": "Work",
            "project_id": project.id,
            "employee_id": employee.id,
            "date": day,
            "unit_amount": hours,
        }
        if job:
            vals["pts_job_id"] = job.id
        return self.Line.create(vals)

    def test_15_no_approval_pending_when_recorded(self):
        self.company_a.pts_require_sheet_approval = False
        # A casual worker without Odoo user, so without timesheet sheet
        casual = self.env["hr.employee"].create(
            {"name": "Casual Worker", "company_id": self.company_a.id}
        )
        self._create_contract(casual, self.company_a, "contract", 10.0)
        line = self._line(casual, self.project_a, date(2025, 3, 3), 4.0)
        self.assertFalse(line.sheet_id)
        self.assertEqual(line.pts_payroll_state, "pending")
        self.assertEqual(line.pts_pay_amount, 40.0)
        payslip = self._payslip(casual, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        self.assertEqual(payslip.pts_timesheet_line_ids, line)
        payslip.compute_sheet()
        payslip.action_payslip_done()
        self.assertEqual(line.pts_payroll_state, "paid")
        self.assertEqual(payslip.get_salary_line_total("PTS_PAY"), 40.0)

    def test_16_no_approval_rate_follows_changes(self):
        self.company_a.pts_require_sheet_approval = False
        line = self._line(self.emp_project, self.project_a, date(2025, 3, 3), 2.0)
        self.assertEqual(line.pts_pay_rate, 12.0)
        line.unit_amount = 3.0
        self.assertEqual(line.pts_pay_amount, 36.0)
        line.pts_job_id = self.job_coordinator
        self.assertEqual(line.pts_pay_rate, 15.0)
        self.assertEqual(line.pts_pay_amount, 45.0)
        # A later rate change does not touch the recorded line...
        self.project_a.pts_rate_ids.filtered(
            lambda r: r.job_id == self.job_coordinator
        ).hourly_rate = 50.0
        self.assertEqual(line.pts_pay_rate, 15.0)
        # ...until it is recomputed.
        line.action_pts_recompute_pay_rate()
        self.assertEqual(line.pts_pay_rate, 50.0)

    def test_17_no_approval_blocked_and_paid_locked(self):
        self.company_a.pts_require_sheet_approval = False
        blocked = self._line(
            self.emp_project, self.project_a, date(2025, 3, 3), 2.0, self.job_rigger
        )
        self.assertEqual(blocked.pts_payroll_state, "blocked")
        self.assertTrue(blocked.pts_block_reason)
        line = self._line(self.emp_contract, self.project_a, date(2025, 3, 3), 4.0)
        payslip = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        payslip.compute_sheet()
        payslip.action_payslip_done()
        self.assertEqual(line.pts_payroll_state, "paid")
        with self.assertRaises(UserError):
            line.write({"unit_amount": 1.0})
        with self.assertRaises(UserError):
            line.unlink()

    def test_18_setting_is_per_company(self):
        self.company_a.pts_require_sheet_approval = False
        line_a = self._line(self.emp_contract, self.project_a, date(2025, 3, 3), 4.0)
        line_b = self._line(self.emp_b, self.project_b, date(2025, 3, 3), 4.0)
        self.assertEqual(line_a.pts_payroll_state, "pending")
        self.assertEqual(line_b.pts_payroll_state, "not_approved")
        self.assertFalse(line_b.pts_rate_origin)

    def test_19_lines_before_disabling_approval_stay_blocked(self):
        line = self._line(self.emp_contract, self.project_a, date(2025, 3, 3), 4.0)
        self.assertEqual(line.pts_payroll_state, "not_approved")
        self.company_a.pts_require_sheet_approval = False
        # Never frozen: it is not paid by accident, it waits for a recompute.
        self.assertEqual(line.pts_payroll_state, "blocked")
        line.action_pts_recompute_pay_rate()
        self.assertEqual(line.pts_payroll_state, "pending")
        self.assertEqual(line.pts_pay_amount, 40.0)

    def test_20_rates_on_project_without_company(self):
        # Projects without company are shared: their rates may use the roles
        # of any company, and the lines take the employee contract company.
        project = self.env["project.project"].create(
            {"name": "PTS Shared Event", "allow_timesheets": True, "company_id": False}
        )
        job_a = self.env["hr.job"].create(
            {"name": "PTS Company A Role", "company_id": self.company_a.id}
        )
        project.pts_rate_ids = [(0, 0, {"job_id": job_a.id, "hourly_rate": 13.0})]
        self.assertEqual(project.pts_rate_ids.job_id, job_a)
        # A project with a company rejects roles of another company
        job_b = self.env["hr.job"].create(
            {"name": "PTS Company B Role", "company_id": self.company_b.id}
        )
        with self.assertRaises(ValidationError):
            self.project_a.pts_rate_ids = [
                (0, 0, {"job_id": job_b.id, "hourly_rate": 13.0})
            ]

    def test_21_rates_are_not_summed_in_groups(self):
        # Adding up hourly rates is meaningless: grouped lists only sum
        # hours and amounts.
        _sheet, lines = self._approved_lines(
            self.emp_contract,
            self.project_a,
            [(date(2025, 3, 3), 4.0), (date(2025, 3, 4), 2.0)],
        )
        groups = self.Line._read_group(
            [("id", "in", lines.ids)],
            ["employee_id"],
            ["pts_pay_amount:sum", "__count"],
        )
        self.assertEqual(groups[0][1:], (60.0, 2))
        for model, field in [
            ("account.analytic.line", "pts_pay_rate"),
            ("hr.contract", "pts_hourly_wage"),
            ("project.project", "pts_default_hourly_rate"),
            ("project.payroll.rate", "hourly_rate"),
        ]:
            self.assertFalse(self.env[model]._fields[field].aggregator, field)

    def test_22_payslip_line_named_in_user_language(self):
        self.env["res.lang"]._activate_lang("es_ES")
        self.rule.with_context(lang="es_ES").name = "Horas de partes"
        self._approved_lines(
            self.emp_contract, self.project_a, [(date(2025, 3, 3), 4.0)]
        )
        payslip = self._payslip(
            self.emp_contract, date(2025, 3, 1), date(2025, 3, 31)
        ).with_context(lang="es_ES")
        payslip.action_pts_load_pending_hours()
        payslip.compute_sheet()
        line = payslip.line_ids.filtered(lambda line: line.code == "PTS_PAY")
        self.assertEqual(line.name, "Horas de partes")

    def test_23_new_contract_reason_and_retry_on_load(self):
        employee = self._create_employee("New Contract Staff", self.company_a)
        contract = self._create_contract(employee, self.company_a, "contract", 11.0)
        contract.state = "draft"
        _sheet, lines = self._approved_lines(
            employee,
            self.project_a,
            [(date(2025, 3, 3), 6.0), (date(2025, 3, 4), 10.0)],
        )
        self.assertEqual(set(lines.mapped("pts_payroll_state")), {"blocked"})
        for reason in lines.mapped("pts_block_reason"):
            self.assertIn(contract.display_name, reason)
            self.assertIn("New", reason)
        # Fixing the contract is enough: loading the hours retries the lines.
        contract.state = "open"
        payslip = self._payslip(employee, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        self.assertEqual(payslip.pts_timesheet_line_ids, lines)
        self.assertEqual(payslip.pts_timesheet_amount, 176.0)
        self.assertFalse(payslip.pts_blocked_line_ids)
        self.assertFalse(any(lines.mapped("pts_block_reason")))

    def test_24_load_does_not_retry_never_frozen_lines(self):
        line = self._line(self.emp_contract, self.project_a, date(2025, 3, 3), 4.0)
        self.company_a.pts_require_sheet_approval = False
        self.assertEqual(line.pts_payroll_state, "blocked")
        self.assertFalse(line.pts_block_reason)
        payslip = self._payslip(self.emp_contract, date(2025, 3, 1), date(2025, 3, 31))
        payslip.action_pts_load_pending_hours()
        self.assertFalse(payslip.pts_timesheet_line_ids)
        self.assertEqual(line.pts_payroll_state, "blocked")
