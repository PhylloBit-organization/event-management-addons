# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import fields, models


class ResUsersSettings(models.Model):
    """The preferences of each user about the frog: the panel writes them."""

    _inherit = "res.users.settings"

    phyllobit_ai_quiet = fields.Boolean(
        string="Assistant: Do Not Disturb",
        help="Phyllobit does not greet or suggest guides.",
    )
    phyllobit_ai_sounds = fields.Boolean(string="Assistant: Sounds")
    phyllobit_ai_in_systray = fields.Boolean(string="Assistant: in the Top Bar")
    phyllobit_ai_position = fields.Char(string="Assistant: Position")
    phyllobit_ai_welcomed = fields.Boolean(string="Assistant: Already Greeted")
