# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..lib import guide_schema
from .ai_guide_step import OPTION_FIELDS, STEP_FIELDS

SOURCES = [
    ("module", "Module"),
    ("manual", "Written by hand"),
    ("recorded", "Recorded"),
    ("ai", "Made by the AI"),
]
# What the JSON of a guide is made of.
GUIDE_FIELDS = (
    "code",
    "name",
    "description",
    "keywords",
    "sequence",
    "required_modules",
    "excluded_modules",
    "group_ids",
    "start_menu",
    "start_action",
    "model_names",
    "view_types",
)


class PhyllobitAiGuide(models.Model):
    """A guide of the frog: when it is offered and its steps.

    The steps are lines, to edit and translate them on the screen, and the whole
    guide can also be read and written as JSON, the format of the engine.
    """

    _name = "phyllobit.ai.guide"
    _inherit = "phyllobit.ai.package.mixin"
    _description = "Assistant Guide"
    _order = "sequence, id"
    _sql_constraints = [  # noqa: RUF012
        ("code_unique", "UNIQUE(code)", "There is already a guide with that code."),
    ]
    _own_fields = frozenset({"active", "sequence", "state", "customized", "learned"})
    _package_prefix = "guide_"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(
        required=True,
        copy=False,
        help="Its fixed name: lowercase letters, numbers and «_».",
    )
    description = fields.Char(
        translate=True, help="What it teaches, in one line. The AI reads it too."
    )
    keywords = fields.Text(
        translate=True,
        help="How users ask for it, one phrase per line. Phyllobit uses them to find "
        "the guide without the AI.",
    )
    learned = fields.Text(
        string="Learned Phrases",
        copy=False,
        help="Users' questions that were about this guide, one per line. They are "
        "added from the list of questions, and module updates keep them.",
    )
    sequence = fields.Integer(default=100)
    active = fields.Boolean(default=True)
    state = fields.Selection(
        [("draft", "Draft"), ("published", "Published")],
        required=True,
        default="draft",
        help="The users only see the published guides.",
    )
    source = fields.Selection(
        SOURCES, required=True, default="manual", readonly=True, copy=False
    )
    required_modules = fields.Char(
        help="Technical names, separated by commas. The guide is only offered if all "
        "of them are installed."
    )
    excluded_modules = fields.Char(
        help="Technical names, separated by commas. The guide is not offered if any of "
        "them is installed."
    )
    group_ids = fields.Many2many(
        "res.groups",
        string="Groups",
        help="Only for users in any of these groups. Empty: for everybody who has the "
        "menu where it starts.",
    )
    start_menu = fields.Char(
        help="XML ID of the menu where it starts. Users without that menu do not see "
        "the guide. With several, separated by commas, it starts in the first one that "
        "the user has.",
    )
    start_menu_id = fields.Many2one(
        "ir.ui.menu",
        string="Starts In",
        compute="_compute_start_menu_id",
        inverse="_inverse_start_menu_id",
    )
    start_action = fields.Char(help="XML ID of the action, if it is not in any menu.")
    model_names = fields.Char(
        string="Models",
        help="Technical names of the models, separated by commas. On their screens "
        "Phyllobit offers this guide.",
    )
    view_types = fields.Char(
        help="View types (list, kanban, form…), separated by commas, where the guide "
        "can be followed. Empty: any."
    )
    step_ids = fields.One2many(
        "phyllobit.ai.guide.step", "guide_id", string="Steps", copy=True
    )
    step_count = fields.Integer(string="Number of Steps", compute="_compute_step_count")
    definition = fields.Text(
        string="JSON",
        compute="_compute_definition",
        help="The whole guide in the assistant's format, to copy it to another "
        "database. The texts are in your language.",
    )
    run_ids = fields.One2many("phyllobit.ai.guide.run", "guide_id", string="Usage")
    run_count = fields.Integer(string="Times Followed", compute="_compute_usage")
    finished_rate = fields.Integer(
        string="Finished (%)",
        compute="_compute_usage",
        help="Out of the times it was followed, how many reached the end.",
    )
    good_count = fields.Integer(string="Useful", compute="_compute_usage")
    bad_count = fields.Integer(string="Not Useful", compute="_compute_usage")
    lost_count = fields.Integer(
        string="Steps Not Found",
        compute="_compute_usage",
        help="Times that an element of the guide was not on the screen.",
    )

    @api.depends("step_ids")
    def _compute_step_count(self):
        for guide in self:
            guide.step_count = len(guide.step_ids)

    @api.depends("run_ids")
    def _compute_usage(self):
        Run = self.env["phyllobit.ai.guide.run"]
        of_these = [("guide_id", "in", self.ids)]

        def count(domain):
            groups = Run._read_group(of_these + domain, ["guide_id"], ["__count"])
            return {guide.id: number for guide, number in groups}

        runs = count([])
        finished = count([("state", "=", "finished")])
        good = count([("rating", "=", "good")])
        bad = count([("rating", "=", "bad")])
        lost = count([("lost_step", "not in", [False, ""])])
        for guide in self:
            key = guide.id or guide._origin.id
            total = runs.get(key, 0)
            guide.run_count = total
            guide.finished_rate = (
                round(100 * finished.get(key, 0) / total) if total else 0
            )
            guide.good_count = good.get(key, 0)
            guide.bad_count = bad.get(key, 0)
            guide.lost_count = lost.get(key, 0)

    @api.depends("start_menu")
    def _compute_start_menu_id(self):
        for guide in self:
            guide.start_menu_id = self._menu_of(guide.start_menu)

    def _inverse_start_menu_id(self):
        for guide in self:
            guide.start_menu = self._xmlid_of_menu(guide.start_menu_id)

    @api.model
    def _xmlid_of_menu(self, menu):
        """A guide keeps the XML ID: the number changes in each database."""
        xmlid = menu.get_external_id().get(menu.id) if menu else ""
        if menu and not xmlid:
            raise ValidationError(
                self.env._(
                    "The menu «%s» was made by hand and has no XML ID: a guide cannot "
                    "use it.",
                    menu.complete_name,
                )
            )
        return xmlid

    # ------------------------------------------------------------ constraints

    @api.constrains(
        "code", "name", "state", "start_menu", "start_action", "view_types", "step_ids"
    )
    def _check_definition(self):
        """A draft can be half done; what the users see, never."""
        if self.env.context.get("install_mode"):
            # The packages of the modules are checked whole (_load_guide): here the
            # guide has not got its steps yet.
            return
        for guide in self.filtered(lambda guide: guide.state == "published"):
            problems = guide_schema.check(guide._get_definition())
            if problems:
                raise ValidationError(
                    self.env._(
                        "«%(guide)s» cannot be published yet:\n%(problems)s",
                        guide=guide.name,
                        problems="\n".join(
                            f"· {self._describe(problem)}" for problem in problems[:8]
                        ),
                    )
                )

    @api.model
    def _describe(self, problem):
        """A problem of :mod:`guide_schema` in the words of the user."""
        texts = {
            "bad_code": self.env._(
                "The code can only have lowercase letters, numbers and «_»."
            ),
            "no_name": self.env._("The name is missing."),
            "bad_view": self.env._("That type of view does not exist."),
            "bad_xmlid": self.env._("That is not an XML ID (module.name)."),
            "no_steps": self.env._("It has no steps."),
            "many_steps": self.env._(
                "It has too many steps. Split it into two guides."
            ),
            "repeated_step": self.env._("There are two steps with that name."),
            "step_type": self.env._("That type of step does not exist."),
            "no_target": self.env._("It does not say which element it points at."),
            "no_place": self.env._("It does not say which menu or action it opens."),
            "no_text": self.env._("It has no text."),
            "bad_wait": self.env._("It does not say when to continue."),
            "no_wait_for": self.env._(
                "It waits for something to disappear, but does not say what."
            ),
            "bad_goto": self.env._("It goes to a step that does not exist."),
            "few_options": self.env._("A question needs at least two answers."),
            "no_label": self.env._("An answer has no text."),
            "no_goto": self.env._("An answer leads nowhere."),
            "selector_text": self.env._(
                "The selector looks for a text: it breaks in another language."
            ),
            "selector_position": self.env._(
                "The selector looks for a position: it breaks when the view changes."
            ),
            "selector_syntax": self.env._("The selector is not valid."),
            "not_safe": self.env._(
                "Phyllobit can only press menus, tabs, filters and «New»."
            ),
        }
        text = texts.get(problem.code, problem.code)
        if problem.detail:
            text = f"{text} ({problem.detail})"
        return f"{problem.step}: {text}" if problem.step else text

    # ------------------------------------------------------------- definition

    def _get_definition(self):
        """The guide in the JSON format of the engine, in the language of the user."""
        self.ensure_one()
        # sudo: a user cannot read the groups, and only their names go here.
        groups = self.sudo().group_ids
        return guide_schema.normalize(
            {
                "code": self.code,
                "name": self.name,
                "description": self.description,
                "keywords": self.keywords,
                "sequence": self.sequence,
                "modules": self._split(self.required_modules),
                "without": self._split(self.excluded_modules),
                "groups": list(groups.get_external_id().values()),
                "start": {"menu": self.start_menu, "action": self.start_action},
                "models": self._split(self.model_names),
                "views": self._split(self.view_types),
                "steps": [step._get_definition() for step in self.step_ids],
            }
        )

    @api.model
    def _split(self, names):
        return [name.strip() for name in (names or "").split(",") if name.strip()]

    @api.model
    def _values_from_definition(self, definition):
        """The values of the guide, without its steps."""
        groups = self.env["res.groups"]
        for xmlid in definition["groups"]:
            groups |= self.env.ref(xmlid, raise_if_not_found=False) or groups
        return {
            "code": definition["code"],
            "name": definition["name"],
            "description": definition["description"],
            "keywords": "\n".join(definition["keywords"]),
            "sequence": definition["sequence"],
            "required_modules": ", ".join(definition["modules"]),
            "excluded_modules": ", ".join(definition["without"]),
            "group_ids": [fields.Command.set(groups.ids)],
            "start_menu": definition["start"]["menu"],
            "start_action": definition["start"]["action"],
            "model_names": ", ".join(definition["models"]),
            "view_types": ", ".join(definition["views"]),
        }

    @api.depends(
        *GUIDE_FIELDS,
        *(f"step_ids.{name}" for name in STEP_FIELDS),
        *(f"step_ids.option_ids.{name}" for name in OPTION_FIELDS),
    )
    @api.depends_context("lang")
    def _compute_definition(self):
        for guide in self:
            guide.definition = json.dumps(
                guide_schema.compact(guide._get_definition()),
                ensure_ascii=False,
                indent=2,
            )

    def _set_definition(self, definition):
        """Write a normalized guide in this one, keeping the steps that stay.

        A step is the same one if it has the same name: it keeps its translations.
        """
        self.ensure_one()
        Step = self.env["phyllobit.ai.guide.step"]
        old_steps = {step.key: step for step in self.step_ids}
        commands = []
        for index, step in enumerate(definition["steps"]):
            values = Step._values_from_definition(step, index)
            old = old_steps.pop(step["id"], None)
            options = [
                Command.create(option | {"sequence": 10 * (number + 1)})
                for number, option in enumerate(step["options"])
            ]
            if old:
                same = guide_schema.normalize_step(old._get_definition(), index)
                if step["options"] != same["options"]:
                    values["option_ids"] = [Command.clear(), *options]
                commands.append(Command.update(old.id, values))
            else:
                commands.append(Command.create(values | {"option_ids": options}))
        commands += [Command.delete(step.id) for step in old_steps.values()]
        values = self._values_from_definition(definition)
        if not definition["code"]:
            # A guide that is pasted without its code keeps the one it has.
            del values["code"]
        self.write(values | {"step_ids": commands})

    @api.model
    def _create_draft(self, definition, source="manual"):
        """A new guide with a normalized JSON: one that is pasted, or recorded."""
        name = definition["name"] or self.env._("New guide")
        wanted = definition["code"] or guide_schema.code_from(name)
        code = self._free_code(wanted if guide_schema.CODE.match(wanted) else "guide")
        guide = self.create({"name": name, "code": code, "source": source})
        guide._set_definition(definition | {"name": name, "code": code})
        return guide

    @api.model
    def save_recording(self, definition):
        """The guide that the administrator has just recorded in the browser.

        It is created as the user: only who keeps the guides can do it.

        :return: the action that opens the draft
        """
        guide = guide_schema.normalize(definition)
        for step in guide["steps"]:
            for key in ("target", "open", "wait_for"):
                step[key] = guide_schema.portable(step[key], self._get_action_xmlid)
        return self._create_draft(guide, "recorded")._get_form_action()

    @api.model
    def _get_action_xmlid(self, number):
        """The buttons of an action have its number, that changes in each database."""
        # sudo: only the administrators of Odoo read these names, and here is only one.
        data = self.env["ir.model.data"].sudo()
        found = data.search(
            [("model", "=like", "ir.actions.%"), ("res_id", "=", number)], limit=1
        )
        return found.complete_name

    def _get_form_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "views": [(False, "form")],
        }

    # ---------------------------------------------------- packages of modules

    @api.model
    def _load_guide_files(self, module, names):
        """Load the packages of guides of a module (``data/guides/<name>.json``).

        Called from an XML data file, in the installation and in every update. The
        guide, its steps and its answers get their own XML ID, so Odoo translates
        them, removes the ones that a new version drops and takes them all away
        when the module is uninstalled.
        """
        for name in names:
            package = f"{module}/{name}"
            for guide in self._read_package("guides", package):
                self._load_guide(module, guide, package=package)

    @api.model
    def _load_guide(self, module, guide, package=""):
        definition = guide_schema.normalize(guide)
        problems = guide_schema.check(definition)
        if problems:
            # For who writes the package, not for the user.
            raise ValueError(f"{module}, {definition['code']}: {problems}")
        root = f"{module}.guide_{definition['code']}"
        existing = self.env.ref(root, raise_if_not_found=False)
        if existing and existing.customized:
            return existing
        values = self._values_from_definition(definition) | {"package": package}
        if not existing:
            values |= {"state": "published", "source": "module"}
        record = self._load_records([{"xml_id": root, "values": values}])
        Step = self.env["phyllobit.ai.guide.step"]
        steps = Step._load_records(
            [
                {
                    "xml_id": f"{root}__{step['id']}",
                    "values": Step._values_from_definition(step, index)
                    | {"guide_id": record.id},
                }
                for index, step in enumerate(definition["steps"])
            ]
        )
        self.env["phyllobit.ai.guide.option"]._load_records(
            [
                {
                    "xml_id": f"{root}__{step['id']}__{index + 1}",
                    "values": option
                    | {"step_id": step_record.id, "sequence": 10 * (index + 1)},
                }
                for step, step_record in zip(definition["steps"], steps, strict=True)
                for index, option in enumerate(step["options"])
            ]
        )
        return record

    def action_restore(self):
        """Forget what was changed by hand: the guide as its module brings it."""
        self.ensure_one()
        if not (self.package and self.customized):
            return
        guide = self._find_original(self._read_package("guides", self.package))
        # In the language of the packages: the others come from their translations.
        original = self.with_context(lang=None)
        keep = {step["id"] for step in guide_schema.normalize(guide)["steps"]}
        original.step_ids.filtered(lambda step: step.key not in keep).unlink()
        original.step_ids.option_ids.unlink()
        original._forget_changes()
        original._load_guide(self.package.partition("/")[0], guide, self.package)
        self._load_translations()

    def _get_package_records(self):
        return [self, self.step_ids, self.step_ids.option_ids]

    # ------------------------------------------------------------------- CRUD

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        for vals in vals_list:
            vals["state"] = "draft"
        return vals_list

    # ---------------------------------------------------------------- buttons

    def action_try(self):
        """The frog does this guide now, also when it is a draft."""
        self.ensure_one()
        self.env["phyllobit.ai.service"]._check_enabled()
        definition = self._get_definition()
        problems = guide_schema.check(definition)
        if problems:
            raise UserError(
                "\n".join(self._describe(problem) for problem in problems[:8])
            )
        menus = self.env["phyllobit.ai.service"]._get_user_menus()
        return {
            "type": "ir.actions.client",
            "tag": "phyllobit_ai_assistant.play",
            "params": {"guide": self._get_catalog_entry(menus)},
        }

    def action_record(self):
        """The frog writes down what the user does now (engine/recorder.js)."""
        self.env["phyllobit.ai.service"]._check_enabled()
        return {"type": "ir.actions.client", "tag": "phyllobit_ai_assistant.record"}

    def action_publish(self):
        self.state = "published"

    def action_draft(self):
        self.state = "draft"

    def action_view_runs(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "phyllobit_ai_assistant.action_guide_run"
        )
        return action | {"domain": [("guide_id", "=", self.id)], "context": {}}

    # ---------------------------------------------------------------- catalog

    @api.model
    def _get_catalog(self):
        """The guides that the user can follow, ready for the browser."""
        # The same menus that the web client has: not one more.
        menus = self.env["phyllobit.ai.service"]._get_user_menus()
        return [guide._get_catalog_entry(menus) for guide in self._get_allowed(menus)]

    @api.model
    def _get_names(self):
        """The same guides without their steps, for the AI."""
        menus = self.env["phyllobit.ai.service"]._get_user_menus()
        return [
            {
                "code": guide.code,
                "name": guide.name,
                "description": guide.description or "",
            }
            for guide in self._get_allowed(menus)
        ]

    @api.model
    def _get_allowed(self, menus):
        """The guides of the user.

        A guide is there when its modules are installed, the user is in its groups
        and has the menu where it starts.

        :param dict menus: the menus of the user (``_get_user_menus``)
        """
        installed = self.env["ir.module.module"]._installed()
        groups = self.env.user.groups_id
        result = self.browse()
        for guide in self.search([("state", "=", "published")]):
            if guide.start_menu and not self._get_menu(guide.start_menu, menus):
                continue
            # sudo: a user cannot read the groups, and here they are only compared.
            allowed = guide.sudo().group_ids
            if allowed and not allowed & groups:
                continue
            if not all(
                name in installed for name in self._split(guide.required_modules)
            ) or any(name in installed for name in self._split(guide.excluded_modules)):
                continue
            result |= guide
        return result

    def _get_catalog_entry(self, menus):
        """The guide for the browser: each place is already the one of this user."""
        definition = self._get_definition()
        for key in ("modules", "without", "groups"):
            del definition[key]
        definition["keywords"] += self._get_learned()
        for step in definition["steps"]:
            for key in ("target", "open", "wait_for"):
                step[key] = guide_schema.resolve(step[key], self._get_number)
        start = definition["start"]
        for place in (start, *definition["steps"]):
            # Without any of them, the frog says that the user has not that menu.
            place["menu"] = self._get_menu(place["menu"], menus) or place["menu"]
        app = menus.get(start["menu"], {}).get("app") or {
            "xmlid": "general",
            "name": self.env._("General"),
        }
        return {**definition, "app": app}

    def _get_learned(self):
        return [
            line.strip() for line in (self.learned or "").splitlines() if line.strip()
        ]

    def _learn(self, phrase):
        """From now on, the frog knows without the AI that this is asked with it."""
        self.ensure_one()
        phrase = " ".join(phrase.split())
        if phrase and phrase not in self._get_learned():
            self.learned = "\n".join([*self._get_learned(), phrase])

    @api.model
    def _get_learned_notice(self):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._(
                    "Added. Users will have it the next time they open Odoo."
                ),
                # A window that was open has finished its work.
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    @api.model
    def _get_number(self, xmlid):
        record = self.env.ref(xmlid, raise_if_not_found=False)
        return record.id if record else False
