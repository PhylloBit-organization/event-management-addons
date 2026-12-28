# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        """Tell the web client whether this user has the assistant."""
        result = super().session_info()
        if self.env.user._is_internal():
            service = self.env["phyllobit.ai.service"]
            if service._is_enabled():
                result["phyllobit_ai"] = service._get_session_info()
        return result
