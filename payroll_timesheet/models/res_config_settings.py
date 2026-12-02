from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pts_require_sheet_approval = fields.Boolean(
        related="company_id.pts_require_sheet_approval",
        readonly=False,
    )
