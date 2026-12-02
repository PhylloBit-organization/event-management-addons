from odoo import models

PROJECT_TRACKINGS = ("project_only", "task_in_project")


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    # ------------------------------------------------------------------
    # Native hooks
    # ------------------------------------------------------------------
    def _timesheet_service_generation(self):
        """Rename grouped projects once the native generation is done (RF-6).

        Renaming here (and not only in ``_timesheet_create_project``) also
        covers lines that the native code attaches through its internal maps
        without calling ``_timesheet_create_project`` (e.g. two lines sharing
        the same project template).
        """
        res = super()._timesheet_service_generation()
        self._sps_rename_grouped_projects()
        return res

    def _timesheet_create_project(self):
        """Reuse the single project of the order instead of creating one.

        The native ``_timesheet_service_generation`` only calls this method
        when it has decided that a new project is needed. As its reuse maps
        are keyed by ``(order, project template)``, it decides so once per
        distinct template: this is the point where every line is redirected
        to the project already linked to the order (RF-1, RF-3, RF-7).
        """
        self.ensure_one()
        project = self._sps_get_order_single_project()
        if not project:
            project = super()._timesheet_create_project()
            template = self.product_id.project_template_id
            if template:
                # The project is a copy of this template: remember it so the
                # same template is never merged into it again (RF-4).
                project.sps_merged_template_ids = [(4, template.id)]
            return project
        self.write({"project_id": project.id})
        self._sps_merge_template_into_project(project)
        return project

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _sps_get_order_single_project(self):
        """Return the project shared by the order of the line, if any.

        Candidates, in this order:

        1. the project of another line of the same order that generates a
           project (``project_only`` / ``task_in_project``);
        2. ``order.project_id``, when it is not a global project
           (see ``_sps_order_project_is_reusable``).

        A candidate from another company is discarded (RF-9): the native
        behaviour applies and a note is posted on the order.

        :return: ``project.project`` recordset (empty if none applies)
        """
        self.ensure_one()
        order = self.order_id
        sibling = self.search(
            [
                ("order_id", "=", order.id),
                ("id", "!=", self.id),
                ("project_id", "!=", False),
                ("product_id.service_tracking", "in", PROJECT_TRACKINGS),
            ],
            order="sequence, id",
            limit=1,
        )
        project = sibling.project_id
        if not project and self._sps_order_project_is_reusable():
            project = order.project_id
        if project and project.company_id and project.company_id != self.company_id:
            order.message_post(
                body=self.env._(
                    "Project %(project)s belongs to company %(project_company)s "
                    "and cannot be reused for line %(line)s of company "
                    "%(line_company)s: a new project has been created.",
                    project=project.display_name,
                    project_company=project.company_id.display_name,
                    line=self.display_name,
                    line_company=self.company_id.display_name,
                )
            )
            return self.env["project.project"]
        return project

    def _sps_order_project_is_reusable(self):
        """Tell whether ``order.project_id`` may host the project lines (RF-8).

        ``order.project_id`` can be filled in two legitimate ways:

        * manually by the user before confirming the order;
        * by the native generation, with the project created for the first
          project-generating line of the order (previous generation pass:
          re-confirmation or line added to a confirmed order).

        It can also be filled by the native generation with the *global*
        project of a ``task_global_project`` product. Within one generation
        pass that never happens before this check, because the native code
        processes ``project_only`` / ``task_in_project`` lines first and the
        ``task_global_project`` lines afterwards. It may however come from a
        previous pass, so the project is rejected whenever it matches the
        global project of any ``task_global_project`` line of the order
        (product setting or project of the task already generated).
        """
        self.ensure_one()
        order = self.order_id
        project = order.project_id
        if not project:
            return False
        global_lines = order.order_line.filtered(
            lambda sol: sol.product_id.service_tracking == "task_global_project"
        )
        global_projects = global_lines.task_id.project_id
        for sol in global_lines:
            global_projects |= sol.product_id.with_company(sol.company_id).project_id
        return project not in global_projects

    def _sps_merge_template_into_project(self, project):
        """Copy the project template of the line into ``project`` (RF-4).

        Copies the template stages and its tasks (root tasks with their
        sub-tasks, keeping the hierarchy and dependencies) and links them to
        the line, as the native code does when it duplicates a template.
        A template is merged only once per project.
        """
        self.ensure_one()
        template = self.product_id.project_template_id
        if (
            not template
            or template == project
            or template in project.sps_merged_template_ids
        ):
            return
        # Stages first, so copied tasks do not land in unlinked stages.
        project.type_ids = [(4, stage.id) for stage in template.type_ids]
        root_tasks = (
            self.env["project.task"]
            .with_context(active_test=False)
            .search([("project_id", "=", template.id), ("parent_id", "=", False)])
        )
        if root_tasks:
            # Same approach as the native ``project.project.map_tasks``, which
            # cannot be reused as it replaces all the tasks of the project.
            defaults = project._map_tasks_default_values(project)
            defaults["milestone_id"] = False
            new_tasks = root_tasks.with_context(copy_project=True).copy(defaults)
            subtasks = new_tasks._get_all_subtasks()
            hidden_subtasks = subtasks.filtered(lambda t: not t.display_in_project)
            subtasks.filtered(lambda t: t.project_id == template).write(
                {"project_id": project.id}
            )
            hidden_subtasks.write({"display_in_project": False})
            # Template milestones are not merged: drop links to them.
            (new_tasks | subtasks).filtered(
                lambda t: t.milestone_id and t.milestone_id.project_id != project
            ).write({"milestone_id": False})
            (new_tasks | subtasks).write(
                {
                    "sale_line_id": self.id,
                    "partner_id": self.order_id.partner_id.id,
                }
            )
            subtasks.write({"sale_order_id": self.order_id.id})
        project.sps_merged_template_ids = [(4, template.id)]

    def _sps_project_base_name(self):
        """Return the native base name of the order project.

        Mirrors the expression of ``_timesheet_create_project_prepare_values``
        without calling it, as that method may create an analytic account.
        """
        self.ensure_one()
        order = self.order_id
        if order.client_order_ref:
            return f"{order.client_order_ref} - {order.name}"
        return order.name

    def _sps_rename_grouped_projects(self):
        """Rename to the base name the projects grouping several lines (RF-6).

        Only projects generated by the order itself are renamed: a project
        chosen manually by the user keeps its name. A project with a single
        line keeps the native name (``<order> - <template>`` or product).
        """
        for order in self.order_id:
            lines = order.order_line.filtered(
                lambda sol: (
                    sol.project_id
                    and sol.product_id.service_tracking in PROJECT_TRACKINGS
                )
            )
            for project in lines.project_id:
                if project.reinvoiced_sale_order_id != order:
                    continue
                project_lines = lines.filtered(
                    lambda sol, p=project: sol.project_id == p
                )
                if len(project_lines) < 2:
                    continue
                base_name = project_lines[0]._sps_project_base_name()
                if project.name != base_name:
                    project.name = base_name
