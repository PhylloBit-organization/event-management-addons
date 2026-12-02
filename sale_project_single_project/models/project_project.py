from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = "project.project"

    sps_merged_template_ids = fields.Many2many(
        comodel_name="project.project",
        relation="project_project_sps_merged_template_rel",
        column1="project_id",
        column2="template_id",
        string="Merged Project Templates",
        copy=False,
        help="Technical field: project templates whose tasks and stages have "
        "already been copied into this project when grouping the service "
        "lines of a sale order. Prevents copying the same template twice.",
    )
