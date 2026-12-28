# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Any data that the user can see can be asked from this version on: it starts
    turned on, as in a new installation. An update does not create the first values of
    the settings, so that a box that somebody has unticked stays that way."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    key = "phyllobit_ai_assistant.wide"
    if not env["ir.config_parameter"].search_count([("key", "=", key)]):
        env["ir.config_parameter"]._load_records(
            [
                {
                    "xml_id": "phyllobit_ai_assistant.parameter_wide",
                    "values": {"key": key, "value": "True"},
                    "noupdate": True,
                }
            ]
        )
