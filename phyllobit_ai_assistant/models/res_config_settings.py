# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .. import lib

KEY_PARAMETER = "phyllobit_ai_assistant.api_key"


class ResConfigSettings(models.TransientModel):
    """Settings › Phyllobit AI Assistant.

    The first values are in ``data/parameters.xml``: Odoo deletes the parameter of an
    unticked box, so a missing one is «no» and never «as at the beginning».
    """

    _inherit = "res.config.settings"

    phyllobit_ai_enabled = fields.Boolean(
        string="Assistant",
        config_parameter="phyllobit_ai_assistant.enabled",
        help="Phyllobit, its guides and its chat. Without it, nothing is loaded.",
    )
    group_phyllobit_ai_everybody = fields.Boolean(
        string="For Every Employee",
        implied_group="phyllobit_ai_assistant.group_user",
        help="Off: only for users with the assistant ticked in their access rights, to "
        "try it with some of them first.",
    )
    phyllobit_ai_retention_days = fields.Integer(
        string="Days to Keep the Usage",
        config_parameter="phyllobit_ai_assistant.retention_days",
        help="Guides followed and questions older than this are deleted. 0: never.",
    )

    phyllobit_ai_chat = fields.Boolean(
        string="Artificial Intelligence",
        config_parameter="phyllobit_ai_assistant.ai",
        help="For the questions that Phyllobit cannot answer on its own. Without it, "
        "the guides, the menus and the quick questions still work.",
    )
    phyllobit_ai_data = fields.Boolean(
        string="Questions About the Data",
        config_parameter="phyllobit_ai_assistant.data",
        help="How many bills this month, how much per vendor… Each user only gets what "
        "they can already see in Odoo.",
    )
    phyllobit_ai_wide = fields.Boolean(
        string="All the Data",
        config_parameter="phyllobit_ai_assistant.wide",
        help="Any record that the user can open in Odoo, not only the prepared data. "
        "Off: only the data of the list «Data».",
    )
    phyllobit_ai_fill = fields.Boolean(
        string="Prepare Documents",
        config_parameter="phyllobit_ai_assistant.fill",
        help="«Prepare an invoice for…»: Phyllobit opens the form and fills it in. "
        "Only the user reviews it and saves it.",
    )
    phyllobit_ai_level = fields.Selection(
        [("basic", "Basic (recommended)"), ("advanced", "Advanced")],
        string="Level",
        config_parameter="phyllobit_ai_assistant.level",
        default="basic",
    )
    phyllobit_ai_threshold = fields.Float(
        string="Minimum Confidence",
        config_parameter="phyllobit_ai_assistant.threshold",
        help="From 0 to 1. When Phyllobit is this sure of a guide, it offers it "
        "straight away, without asking the AI. A higher value sends more questions to "
        "the AI.",
    )
    phyllobit_ai_daily_quota = fields.Integer(
        string="Daily Questions per User",
        config_parameter="phyllobit_ai_assistant.daily_quota",
        help="Only the ones that go to the AI. 0: no limit.",
    )
    phyllobit_ai_monthly_limit = fields.Float(
        string="Monthly Limit (USD)",
        config_parameter="phyllobit_ai_assistant.monthly_limit",
        help="When everybody together has spent this, the AI stops until next month. "
        "0: no limit.",
    )
    # Without «config_parameter»: the saved key never goes back to the browser.
    phyllobit_ai_api_key = fields.Char(
        string="Key",
        groups="base.group_system",
        help="It is kept on the server and never shown again. Type a new one only to "
        "change it.",
    )
    phyllobit_ai_saved_key = fields.Char(
        string="Saved Key",
        compute="_compute_phyllobit_ai",
        groups="base.group_system",
    )
    phyllobit_ai_prices = fields.Char(
        string="Price List",
        config_parameter="phyllobit_ai_assistant.prices",
        help="JSON: dollars per million tokens for each model. Used to work out what "
        "each question costs.",
    )
    phyllobit_ai_has_shared_key = fields.Boolean(compute="_compute_phyllobit_ai")
    phyllobit_ai_month_cost = fields.Float(
        string="Spent This Month (USD)",
        digits=(16, 4),
        compute="_compute_phyllobit_ai",
    )

    @api.depends("company_id")
    def _compute_phyllobit_ai(self):
        names = self.env["phyllobit.ai.service"]._get_key_parameters()
        # sudo: only to know whether there is one, not which one.
        params = self.env["ir.config_parameter"].sudo()
        shared = any(params.get_param(name) for name in names if name != KEY_PARAMETER)
        key = params.get_param(KEY_PARAMETER) or ""
        cost = self.env["phyllobit.ai.log"]._get_month_cost()
        for settings in self:
            settings.phyllobit_ai_has_shared_key = shared
            settings.phyllobit_ai_saved_key = key and f"••••{key[-4:]}"
            settings.phyllobit_ai_month_cost = cost

    def set_values(self):
        result = super().set_values()
        key = (self.phyllobit_ai_api_key or "").strip()
        if key:
            # sudo: the same as the settings of Odoo with their own parameters.
            self.env["ir.config_parameter"].sudo().set_param(KEY_PARAMETER, key)
            # And it is not kept in this record, which lasts some hours.
            self.phyllobit_ai_api_key = False
        return result

    def action_phyllobit_ai_remove_key(self):
        """It goes on with its guides, or with the key of another module."""
        self.check_access("write")
        # sudo: the same as in set_values.
        self.env["ir.config_parameter"].sudo().set_param(KEY_PARAMETER, False)
        return {"type": "ir.actions.client", "tag": "reload"}

    @api.constrains("phyllobit_ai_prices", "phyllobit_ai_threshold")
    def _check_phyllobit_ai(self):
        for settings in self:
            _prices, problem = lib.ai.pricing.read_prices(settings.phyllobit_ai_prices)
            if problem:
                raise ValidationError(
                    self.env._("The AI price list is not valid: %s", problem)
                )
            if not 0 <= settings.phyllobit_ai_threshold <= 1:
                raise ValidationError(
                    self.env._("The minimum confidence goes from 0 to 1.")
                )

    def action_phyllobit_ai_test(self):
        """Check the key and the model, without spending anything."""
        self.ensure_one()
        service = self.env["phyllobit.ai.service"]
        key = (self.phyllobit_ai_api_key or "").strip() or service._get_api_key()
        if not key:
            raise UserError(self.env._("There is no key yet."))
        model = service._get_setting(f"model_{self.phyllobit_ai_level or 'basic'}")
        try:
            lib.ai.AiClient(key, model).check()
        except lib.ai.AiError as error:
            raise UserError(service._tell_error(error.code)) from error
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._(
                    "The connection works. Model in use: %s.",
                    lib.ai.pricing.label(model),
                ),
            },
        }

    def action_phyllobit_ai_questions(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "phyllobit_ai_assistant.action_log"
        )

    def action_phyllobit_ai_guides(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "phyllobit_ai_assistant.action_guide"
        )
