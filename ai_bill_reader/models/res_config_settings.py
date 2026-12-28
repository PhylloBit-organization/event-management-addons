from odoo import api, fields, models
from odoo.exceptions import UserError

from .. import lib as reader
from . import messages

MODEL_SELECTION = [(key, info["label"]) for key, info in reader.pricing.MODELS.items()]


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ai_reader_api_key = fields.Char(
        string="Anthropic API Key",
        config_parameter="ai_bill_reader.api_key",
        groups="base.group_system",
    )
    ai_reader_model = fields.Selection(
        selection=MODEL_SELECTION,
        string="AI Model",
        config_parameter="ai_bill_reader.model",
        default=reader.pricing.DEFAULT_MODEL,
    )
    ai_reader_second_pass = fields.Boolean(
        string="Second Reading",
        config_parameter="ai_bill_reader.second_pass",
        help="When the numbers of a reading do not add up, read the PDF again "
        "more carefully (only those bills cost a second request).",
    )
    ai_reader_second_model = fields.Selection(
        selection=MODEL_SELECTION,
        string="AI Model of the Second Reading",
        config_parameter="ai_bill_reader.second_model",
        default=reader.pricing.DEFAULT_MODEL,
    )
    ai_reader_max_pages = fields.Integer(
        string="Most Pages per PDF",
        config_parameter="ai_bill_reader.max_pages",
        default=20,
    )
    ai_reader_auto = fields.Boolean(related="company_id.ai_reader_auto", readonly=False)
    ai_reader_line_mode = fields.Selection(
        related="company_id.ai_reader_line_mode", readonly=False
    )
    ai_reader_create_partner = fields.Boolean(
        related="company_id.ai_reader_create_partner", readonly=False
    )
    ai_reader_monthly_limit = fields.Integer(
        related="company_id.ai_reader_monthly_limit", readonly=False
    )
    ai_reader_month_documents = fields.Integer(
        string="Documents Read This Month", compute="_compute_ai_reader_month"
    )
    ai_reader_month_cost = fields.Float(
        string="Cost This Month (USD)",
        digits=(16, 2),
        compute="_compute_ai_reader_month",
    )

    @api.depends("company_id")
    def _compute_ai_reader_month(self):
        for settings in self:
            documents, cost = settings.company_id._ai_reader_month_usage()
            settings.ai_reader_month_documents = documents
            settings.ai_reader_month_cost = cost

    def action_ai_reader_test(self):
        """Check the key and the model without spending tokens."""
        self.ensure_one()
        key = (self.ai_reader_api_key or "").strip()
        if not key:
            raise UserError(messages.error_sentence(self.env, "no_key"))
        engine = reader.ClaudeEngine(key, model=self.ai_reader_model, max_retries=0)
        try:
            engine.check()
        except reader.ReaderError as error:
            raise UserError(
                messages.error_sentence(self.env, error.code, {"detail": error.detail})
            ) from error
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("The key works with %s.", self.ai_reader_model),
            },
        }

    def action_ai_reader_usage(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "ai_bill_reader.action_ai_bill_reader_usage"
        )
