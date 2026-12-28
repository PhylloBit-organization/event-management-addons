# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import api, models


class PhyllobitAiService(models.AbstractModel):
    _inherit = "phyllobit.ai.service"

    @api.model
    def _get_key_parameters(self):
        """The key of the reader of bills is also good for the assistant."""
        return [*super()._get_key_parameters(), "ai_bill_reader.api_key"]
