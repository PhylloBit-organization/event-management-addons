# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json

from odoo import fields, models
from odoo.exceptions import ValidationError

from ..lib import guide_schema


class PhyllobitAiGuidePaste(models.TransientModel):
    """Bring a guide written as JSON: from another database, or by hand."""

    _name = "phyllobit.ai.guide.paste"
    _description = "Paste an Assistant Guide"

    guide_id = fields.Many2one("phyllobit.ai.guide", string="Replaces", readonly=True)
    definition = fields.Text(string="JSON", required=True)

    def action_paste(self):
        """The pasted guide in the one that was open, or in a new draft."""
        self.ensure_one()
        definition = self._read_definition()
        guide = self.guide_id
        if guide:
            guide._set_definition(definition | {"code": guide.code})
        else:
            guide = self.env["phyllobit.ai.guide"]._create_draft(definition)
        return guide._get_form_action()

    def _read_definition(self):
        """What has been pasted, or where its mistake is."""
        not_a_guide = self.env._(
            "That text is not a guide. Copy the whole text of its JSON tab again."
        )
        try:
            definition = guide_schema.normalize(json.loads(self.definition))
        except json.JSONDecodeError as error:
            raise ValidationError(
                self.env._(
                    "The text is broken near line %(line)s, character %(character)s. "
                    "Usually a comma, a quotation mark or a bracket is missing or left "
                    "over just before.",
                    line=error.lineno,
                    character=error.colno,
                )
            ) from error
        except (ValueError, TypeError, AttributeError) as error:
            raise ValidationError(not_a_guide) from error
        if not definition["steps"]:
            raise ValidationError(not_a_guide)
        return definition
