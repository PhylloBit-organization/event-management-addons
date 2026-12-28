# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import api, fields, models

from ..lib import guide_schema

# What the JSON of a guide takes from its steps and from their answers.
STEP_FIELDS = (
    "sequence",
    "key",
    "type",
    "text",
    "target",
    "open_target",
    "wait",
    "wait_target",
    "menu",
    "action",
    "goto",
    "auto_allowed",
    "user_only",
    "optional",
    "otherwise",
)
OPTION_FIELDS = ("sequence", "label", "goto", "goto_guide")


class PhyllobitAiGuideStep(models.Model):
    """One step of a guide: what the frog points at, says or asks."""

    _name = "phyllobit.ai.guide.step"
    _inherit = "phyllobit.ai.package.texts"
    _description = "Step of an Assistant Guide"
    _order = "sequence, id"
    _rec_name = "key"

    guide_id = fields.Many2one(
        "phyllobit.ai.guide", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=1000)
    key = fields.Char(
        string="Step", help="A short name, for the steps that jump to this one."
    )
    type = fields.Selection(
        [
            ("point", "Point at an element"),
            ("say", "Say something"),
            ("ask", "Ask a question"),
            ("navigate", "Go to a menu"),
            ("auto", "Phyllobit presses it"),
            ("end", "Finish"),
        ],
        required=True,
        default="point",
    )
    text = fields.Text(
        translate=True,
        help="What Phyllobit says: one short instruction. «**New**» is seen in bold.",
    )
    target = fields.Text(
        string="Element",
        help="CSS selector of the element. If there are several, one per line, the "
        "first one found on the screen is used.",
    )
    open_target = fields.Text(
        string="Open First",
        help="What to open when the element is not in sight: a tab or a drop-down "
        "menu.",
    )
    wait = fields.Selection(
        [
            ("click", "The user presses it"),
            ("value", "The field has a value"),
            ("appear", "Something appears"),
            ("disappear", "Something disappears"),
            ("next", "The user presses «Next»"),
        ],
        string="Continues When",
    )
    wait_target = fields.Text(
        string="What Appears or Disappears", help="CSS selector, one per line."
    )
    menu = fields.Char(
        string="Menu XML ID",
        help="XML ID of the menu to open. With several, separated by commas, it opens "
        "the first one that the user has.",
    )
    menu_id = fields.Many2one(
        "ir.ui.menu", compute="_compute_menu_id", inverse="_inverse_menu_id"
    )
    action = fields.Char(help="XML ID of the action to open, if it is not in any menu.")
    goto = fields.Char(string="Then Go To", help="Empty: the next step.")
    auto_allowed = fields.Boolean(
        string="Do It for Me",
        help="The user can ask Phyllobit to press it. Only menus, tabs, filters and "
        "«New»: nothing that writes.",
    )
    user_only = fields.Boolean(
        string="Only the User",
        help="A button that saves, confirms, sends or deletes: Phyllobit never presses "
        "it. Buttons that belong to a view are marked automatically.",
    )
    optional = fields.Boolean(help="If the element is not there, it is skipped.")
    otherwise = fields.Char(
        string="Without It, Go To",
        help="The step where it goes when the element is not there: an empty list, "
        "for example.",
    )
    option_ids = fields.One2many(
        "phyllobit.ai.guide.option", "step_id", string="Answers", copy=True
    )

    @api.depends("menu")
    def _compute_menu_id(self):
        for step in self:
            step.menu_id = step.guide_id._menu_of(step.menu)

    def _inverse_menu_id(self):
        for step in self:
            step.menu = step.guide_id._xmlid_of_menu(step.menu_id)

    def _get_definition(self):
        self.ensure_one()
        return {
            "id": self.key or f"step_{self.id or self._origin.id or 0}",
            "type": self.type,
            "text": self.text,
            "target": self.target,
            "open": self.open_target,
            "wait": self.wait,
            "wait_for": self.wait_target,
            "menu": self.menu,
            "action": self.action,
            "goto": self.goto,
            "auto_allowed": self.auto_allowed,
            "user_only": self.user_only,
            "optional": self.optional,
            "otherwise": self.otherwise,
            "options": [
                {
                    "label": option.label,
                    "goto": option.goto,
                    "goto_guide": option.goto_guide,
                }
                for option in self.option_ids
            ],
        }

    @api.model
    def _values_from_definition(self, step, index):
        """The values of a normalized step, without its answers."""
        return {
            "key": step["id"],
            "sequence": 10 * (index + 1),
            "type": step["type"],
            "text": step["text"],
            "target": "\n".join(step["target"]),
            "open_target": "\n".join(step["open"]),
            "wait": step["wait"] or False,
            "wait_target": "\n".join(step["wait_for"]),
            "menu": step["menu"],
            "action": step["action"],
            "goto": step["goto"],
            "auto_allowed": step["auto_allowed"],
            "user_only": step["user_only"],
            "optional": step["optional"],
            "otherwise": step["otherwise"],
        }

    @api.model_create_multi
    def create(self, vals_list):
        steps = super().create([self._in_safe_hands(vals) for vals in vals_list])
        steps._mark_customized()
        return steps

    def write(self, vals):
        result = super().write(self._in_safe_hands(vals))
        self._mark_customized()
        return result

    def unlink(self):
        self._mark_customized()
        return super().unlink()

    def _mark_customized(self):
        self.guide_id._mark_customized()

    @api.model
    def _in_safe_hands(self, vals):
        """A button that writes is always for the user, whatever the form says."""
        target = guide_schema.as_list(vals.get("target"))
        if any(guide_schema.is_write(selector) for selector in target):
            return {**vals, "user_only": True, "auto_allowed": False}
        return vals


class PhyllobitAiGuideOption(models.Model):
    """An answer to a question of a guide, and where it leads."""

    _name = "phyllobit.ai.guide.option"
    _inherit = "phyllobit.ai.package.texts"
    _description = "Answer in an Assistant Guide"
    _order = "sequence, id"
    _rec_name = "label"

    step_id = fields.Many2one(
        "phyllobit.ai.guide.step", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=100)
    label = fields.Char(string="Answer", required=True, translate=True)
    goto = fields.Char(string="Goes to Step")
    goto_guide = fields.Char(string="Goes to Guide", help="Code of another guide.")

    @api.model_create_multi
    def create(self, vals_list):
        options = super().create(vals_list)
        options._mark_customized()
        return options

    def write(self, vals):
        result = super().write(vals)
        self._mark_customized()
        return result

    def unlink(self):
        self._mark_customized()
        return super().unlink()

    def _mark_customized(self):
        self.step_id._mark_customized()
