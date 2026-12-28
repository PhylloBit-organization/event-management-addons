# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import api, fields, models
from odoo.exceptions import UserError


class PhyllobitAiTeach(models.TransientModel):
    """Say which guide answers a question that the frog did not know."""

    _name = "phyllobit.ai.teach"
    _description = "Teach a Question to the Assistant"

    question = fields.Text(required=True, readonly=True)
    guide_id = fields.Many2one(
        "phyllobit.ai.guide",
        domain=[("state", "=", "published")],
        help="From now on, Phyllobit will offer it when asked this.",
    )

    @api.model
    def _get_open_action(self, question):
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "phyllobit_ai_assistant.action_teach"
        )
        return action | {"context": {"default_question": question}}

    def action_teach(self):
        self.ensure_one()
        if not self.guide_id:
            raise UserError(self.env._("Choose the guide that explains it."))
        self.guide_id._learn(self.question)
        return self.guide_id._get_learned_notice()
