from odoo import Command
from odoo.tests import tagged

from odoo.addons.sale_project.tests.common import TestSaleProjectCommon


@tagged("post_install", "-at_install")
class TestSaleProjectSingleProject(TestSaleProjectCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.Project = cls.env["project.project"].with_context(active_test=False)
        cls.Task = cls.env["project.task"].with_context(active_test=False)

        cls.tpl_a = cls._create_template("A")
        cls.tpl_b = cls._create_template("B")
        cls.tpl_c = cls._create_template("C")

        cls.prod_task = cls._create_service("SPS Task", "task_in_project")
        cls.prod_task_2 = cls._create_service("SPS Task 2", "task_in_project")
        cls.prod_task_3 = cls._create_service("SPS Task 3", "task_in_project")
        cls.prod_project = cls._create_service("SPS Project", "project_only")
        cls.prod_task_a = cls._create_service(
            "SPS Task A", "task_in_project", cls.tpl_a
        )
        cls.prod_task_b = cls._create_service(
            "SPS Task B", "task_in_project", cls.tpl_b
        )
        cls.prod_task_c = cls._create_service(
            "SPS Task C", "task_in_project", cls.tpl_c
        )
        cls.prod_project_b = cls._create_service(
            "SPS Project B", "project_only", cls.tpl_b
        )
        # Native common data: task in the fixed global project of the product.
        cls.prod_global = cls.product_delivery_manual2

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @classmethod
    def _create_template(cls, code):
        template = cls.env["project.project"].create(
            {
                "name": f"SPS Template {code}",
                "type_ids": [Command.create({"name": f"SPS Stage {code}"})],
            }
        )
        cls.env["project.task"].create(
            {
                "name": f"SPS Root {code}",
                "project_id": template.id,
                "child_ids": [
                    Command.create(
                        {"name": f"SPS Sub {code}", "project_id": template.id}
                    )
                ],
            }
        )
        return template

    @classmethod
    def _create_service(cls, name, tracking, template=False):
        return cls.env["product.product"].create(
            {
                "name": name,
                "type": "service",
                "invoice_policy": "delivery",
                "service_type": "manual",
                "uom_id": cls.uom_hour.id,
                "uom_po_id": cls.uom_hour.id,
                "service_tracking": tracking,
                "project_template_id": template and template.id,
                "taxes_id": False,
            }
        )

    def _create_order(self, products, **vals):
        """Create an order with one line per product.

        ``products`` may be a list to repeat a product: a recordset union
        would drop the duplicates.
        """
        return self.env["sale.order"].create(
            dict(
                {
                    "partner_id": self.partner_a.id,
                    "order_line": [
                        Command.create({"product_id": product.id, "product_uom_qty": 1})
                        for product in products
                    ],
                },
                **vals,
            )
        )

    def _project_lines(self, order):
        return order.order_line.filtered(
            lambda sol: (
                sol.product_id.service_tracking in ("project_only", "task_in_project")
            )
        )

    def _tasks_named(self, project, name):
        return self.Task.search([("project_id", "=", project.id), ("name", "=", name)])

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------
    def test_01_no_template(self):
        """T1: three task_in_project lines without template: 1 project."""
        order = self._create_order(self.prod_task | self.prod_task_2 | self.prod_task_3)
        order.action_confirm()
        project = order.order_line.project_id
        self.assertEqual(len(project), 1)
        tasks = order.order_line.task_id
        self.assertEqual(len(tasks), 3)
        self.assertEqual(tasks.project_id, project)

    def test_02_distinct_templates(self):
        """T2: three lines with three templates: 1 project, merged templates."""
        projects_before = self.Project.search_count([])
        order = self._create_order(
            self.prod_task_a | self.prod_task_b | self.prod_task_c
        )
        order.action_confirm()
        project = order.order_line.project_id
        self.assertEqual(len(project), 1)
        self.assertEqual(self.Project.search_count([]), projects_before + 1)
        self.assertEqual(order.project_id, project)
        # One task per line, in the single project.
        self.assertEqual(len(order.order_line.task_id), 3)
        self.assertEqual(order.order_line.task_id.project_id, project)
        for template, line in zip(
            self.tpl_a | self.tpl_b | self.tpl_c, order.order_line, strict=True
        ):
            code = template.name[-1]
            root = self._tasks_named(project, f"SPS Root {code}")
            sub = self._tasks_named(project, f"SPS Sub {code}")
            self.assertEqual(len(root), 1, f"template {code} root task")
            self.assertEqual(len(sub), 1, f"template {code} sub-task")
            self.assertEqual(sub.parent_id, root)
            self.assertEqual((root | sub).sale_line_id, line)
            self.assertEqual(root.partner_id, order.partner_id)
            self.assertEqual(sub.sale_order_id, order)
            self.assertIn(template.type_ids, project.type_ids)
        self.assertEqual(
            project.sps_merged_template_ids, self.tpl_a | self.tpl_b | self.tpl_c
        )
        # Template tasks are left untouched.
        self.assertEqual(len(self.Task.search([("project_id", "=", self.tpl_b.id)])), 2)

    def test_03_same_template(self):
        """T3: two lines sharing a template: its tasks are copied once."""
        order = self._create_order([self.prod_task_a, self.prod_task_a])
        order.action_confirm()
        project = order.order_line.project_id
        self.assertEqual(len(project), 1)
        self.assertEqual(len(self._tasks_named(project, "SPS Root A")), 1)
        self.assertEqual(len(self._tasks_named(project, "SPS Sub A")), 1)
        self.assertEqual(len(order.order_line), 2)
        self.assertEqual(len(order.order_line.task_id), 2)

    def test_04_mixed_trackings(self):
        """T4: project_only + task_in_project, with and without template."""
        order = self._create_order(
            self.prod_project | self.prod_task_a | self.prod_project_b | self.prod_task
        )
        order.action_confirm()
        project = order.order_line.project_id
        self.assertEqual(len(project), 1)
        self.assertEqual(self._project_lines(order).project_id, project)
        self.assertEqual(len(self._tasks_named(project, "SPS Root A")), 1)
        self.assertEqual(len(self._tasks_named(project, "SPS Root B")), 1)

    def test_05_manual_order_project(self):
        """T5: project set on the order by the user: no project created."""
        manual = self.env["project.project"].create(
            {"name": "SPS Manual", "allow_billable": True}
        )
        projects_before = self.Project.search_count([])
        order = self._create_order(
            self.prod_task | self.prod_task_a | self.prod_task_b,
            project_id=manual.id,
        )
        order.action_confirm()
        self.assertEqual(self.Project.search_count([]), projects_before)
        self.assertEqual(order.order_line.project_id, manual)
        self.assertEqual(order.order_line.task_id.project_id, manual)
        self.assertEqual(len(self._tasks_named(manual, "SPS Root A")), 1)
        self.assertEqual(len(self._tasks_named(manual, "SPS Root B")), 1)
        self.assertEqual(manual.name, "SPS Manual", "manual project not renamed")

    def test_06_global_project_line(self):
        """T6: task_global_project line keeps its global project (RF-8, RF-10)."""
        order = self._create_order(
            self.prod_global | self.prod_task_a | self.prod_task_b
        )
        order.action_confirm()
        global_line = order.order_line.filtered(
            lambda sol: sol.product_id == self.prod_global
        )
        self.assertEqual(global_line.task_id.project_id, self.project_global)
        project = self._project_lines(order).project_id
        self.assertEqual(len(project), 1)
        self.assertNotEqual(project, self.project_global)
        self.assertEqual(self._project_lines(order).task_id.project_id, project)

    def test_06b_global_project_then_added_line(self):
        """RF-8: a global project set on the order by a previous pass is not
        reused by lines added later."""
        order = self._create_order(self.prod_global)
        order.action_confirm()
        self.assertEqual(order.project_id, self.project_global)
        order.order_line = [
            Command.create({"product_id": self.prod_task_a.id, "product_uom_qty": 1})
        ]
        new_line = order.order_line.filtered(
            lambda sol: sol.product_id == self.prod_task_a
        )
        self.assertTrue(new_line.project_id)
        self.assertNotEqual(new_line.project_id, self.project_global)
        self.assertFalse(self._tasks_named(self.project_global, "SPS Root A"))

    def test_07_reconfirm(self):
        """T7: confirm, cancel, draft, confirm: nothing duplicated."""
        order = self._create_order(self.prod_task | self.prod_task_a | self.prod_task_b)
        order.action_confirm()
        project = order.order_line.project_id
        projects_count = self.Project.search_count([])
        tasks_count = self.Task.search_count([("project_id", "=", project.id)])
        order._action_cancel()
        order.action_draft()
        order.action_confirm()
        self.assertEqual(order.order_line.project_id, project)
        self.assertEqual(self.Project.search_count([]), projects_count)
        self.assertEqual(
            self.Task.search_count([("project_id", "=", project.id)]), tasks_count
        )

    def test_08_line_added_to_confirmed_order(self):
        """T8: a line added to a confirmed order goes to its project."""
        order = self._create_order(self.prod_task_a)
        order.action_confirm()
        project = order.order_line.project_id
        order.order_line = [
            Command.create({"product_id": self.prod_task_b.id, "product_uom_qty": 1}),
            Command.create({"product_id": self.prod_task.id, "product_uom_qty": 1}),
        ]
        self.assertEqual(order.order_line.project_id, project)
        self.assertEqual(order.order_line.task_id.project_id, project)
        self.assertEqual(len(self._tasks_named(project, "SPS Root B")), 1)
        self.assertEqual(project.name, order.name)

    def test_09_single_line_keeps_native_name(self):
        """T9: one line with template keeps the native project name."""
        order = self._create_order(self.prod_task_a)
        order.action_confirm()
        self.assertEqual(
            order.order_line.project_id.name, f"{order.name} - {self.tpl_a.name}"
        )

    def test_10_grouped_project_renamed(self):
        """T10: several lines: project renamed to the order base name."""
        order = self._create_order(self.prod_task_a | self.prod_task_b)
        order.action_confirm()
        self.assertEqual(order.order_line.project_id.name, order.name)
        order_ref = self._create_order(
            [self.prod_task_a, self.prod_task_a], client_order_ref="SPS-REF"
        )
        order_ref.action_confirm()
        self.assertEqual(
            order_ref.order_line.project_id.name, f"SPS-REF - {order_ref.name}"
        )

    def test_11_orders_confirmed_together(self):
        """T11: two orders confirmed together: one project each."""
        order_1 = self._create_order(self.prod_task_a | self.prod_task_b)
        order_2 = self._create_order(self.prod_task_a | self.prod_task_c)
        (order_1 | order_2).action_confirm()
        project_1 = order_1.order_line.project_id
        project_2 = order_2.order_line.project_id
        self.assertEqual(len(project_1), 1)
        self.assertEqual(len(project_2), 1)
        self.assertNotEqual(project_1, project_2)
        self.assertEqual(order_1.order_line.task_id.project_id, project_1)
        self.assertEqual(order_2.order_line.task_id.project_id, project_2)

    def test_12_project_of_other_company(self):
        """T12: order project of another company: native behaviour + note."""
        company_b = self.env["res.company"].create({"name": "SPS Company B"})
        self.env.user.company_ids |= company_b
        foreign_vals = {
            "name": "SPS Foreign",
            "allow_billable": True,
            "company_id": company_b.id,
        }
        if "allow_timesheets" in self.env["project.project"]._fields:
            # With hr_timesheet installed, avoid an analytic account of
            # company B that the native code would reuse for company A.
            foreign_vals["allow_timesheets"] = False
        foreign = (
            self.env["project.project"].with_company(company_b).create(foreign_vals)
        )
        order = self._create_order(
            self.prod_task | self.prod_task_a, project_id=foreign.id
        )
        order.action_confirm()
        project = order.order_line.project_id
        self.assertEqual(len(project), 1)
        self.assertNotEqual(project, foreign)
        self.assertEqual(project.company_id, order.company_id)
        self.assertFalse(self._tasks_named(foreign, "SPS Root A"))
        self.assertTrue(
            order.message_ids.filtered(lambda m: "SPS Foreign" in (m.body or ""))
        )
