# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from ..lib import data_query, periods

# What a figure and a list say of a question; the first ones, only a figure.
FIGURE_KEYS = ("operation", "measure", "group_by", "compare_with")
KEYS = ("period", "date_field", "order", "limit")


class PhyllobitAiQuery(models.Model):
    """A question with its answer already known: the bills of this month.

    It is a card of the panel, and the frog also answers with it to the usual phrases:
    at once and without the AI.
    """

    _name = "phyllobit.ai.query"
    _inherit = "phyllobit.ai.package.mixin"
    _description = "Quick Question of the Assistant"
    _order = "sequence, id"
    _sql_constraints = [  # noqa: RUF012
        ("code_unique", "UNIQUE(code)", "There is already a question with that code."),
    ]
    _package_prefix = "query_"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(
        required=True,
        copy=False,
        help="Its fixed name: lowercase letters, numbers and «_».",
    )
    keywords = fields.Text(
        translate=True, help="How users ask for it, one phrase per line."
    )
    sequence = fields.Integer(default=100)
    active = fields.Boolean(default=True)
    data_model_id = fields.Many2one(
        "phyllobit.ai.data_model",
        string="Data",
        required=True,
        ondelete="cascade",
        index=True,
    )
    choices = fields.Json(
        compute="_compute_choices", help="What can be chosen for this data."
    )
    answer_type = fields.Selection(
        [("figure", "A figure"), ("list", "A list of records")],
        compute="_compute_answer_type",
        store=True,
        readonly=False,
        help="A figure can be split by something. A list says which records they are, "
        "with some of their fields, and how many there are.",
    )
    operation = fields.Selection(
        [
            ("count", "Count"),
            ("sum", "Total"),
            ("avg", "Average"),
            ("min", "Lowest"),
            ("max", "Highest"),
        ],
        string="Calculation",
        required=True,
        default="count",
    )
    measure = fields.Char(help="What is added up, for each record.")
    group_by = fields.Char(
        string="Split By", help="One row for each of them, with its figure and its bar."
    )
    show = fields.Char(
        string="Fields to Show",
        help="Up to 4, under the name of each record.",
    )
    period = fields.Char(
        help="It is worked out on the day of the question: «this month» is always the "
        "current one.",
    )
    period_label = fields.Char(string="When", compute="_compute_period_label")
    date_field = fields.Char(
        string="Date of the Period",
        help="The date that has to be in the period. The due date, for example, "
        "instead of the usual one.",
    )
    compare_with = fields.Char(
        help="The same figure in another period, with the difference."
    )
    filters = fields.Text(
        required=True, default="[]", help="Only the records that meet all of them."
    )
    order = fields.Selection(
        [
            ("most", "Highest or newest first"),
            ("least", "Lowest or oldest first"),
        ],
        required=True,
        default="most",
    )
    limit = fields.Integer(string="Rows", default=10, help="20 at most.")

    @api.depends("data_model_id", "period")
    @api.depends_context("lang", "uid")
    def _compute_choices(self):
        for query in self:
            data = query.data_model_id
            choices = data.is_available and data._get_choices()
            if choices and query.period not in {None, False, *periods.OFFERED}:
                # «Next 45 days» is not in the list of everybody, but it has a name.
                name = self._tell_period(query.period)
                if name != query.period:
                    choices["periods"].append([query.period, name])
            query.choices = choices

    @api.depends("show")
    def _compute_answer_type(self):
        """With fields to show it is a list, until somebody says something else."""
        for query in self:
            query.answer_type = "list" if query.show else query.answer_type or "figure"

    @api.onchange("data_model_id")
    def _onchange_data(self):
        """The fields of some data are not the ones of another."""
        self.measure = self.group_by = self.show = self.date_field = False
        self.filters = "[]"

    @api.onchange("group_by", "period")
    def _onchange_shape(self):
        """What the form stops offering does not stay behind."""
        if self.group_by or not self.period:
            self.compare_with = False
        if not self.period:
            self.date_field = False

    @api.depends("period")
    @api.depends_context("lang")
    def _compute_period_label(self):
        for query in self:
            query.period_label = self._tell_period(query.period or "")

    @api.model
    def _tell_period(self, text):
        """«This month», «Next 30 days»… in the language of the user."""
        names = {
            "today": self.env._("Today"),
            "yesterday": self.env._("Yesterday"),
            "tomorrow": self.env._("Tomorrow"),
            "this_week": self.env._("This week"),
            "last_week": self.env._("Last week"),
            "next_week": self.env._("Next week"),
            "this_month": self.env._("This month"),
            "last_month": self.env._("Last month"),
            "next_month": self.env._("Next month"),
            "this_quarter": self.env._("This quarter"),
            "last_quarter": self.env._("Last quarter"),
            "this_year": self.env._("This year"),
            "last_year": self.env._("Last year"),
            "until_today": self.env._("Until today"),
            "from_today": self.env._("From today"),
        }
        token = text.strip().lower().replace(" ", "_")
        counted = periods.COUNTED.fullmatch(token)
        if counted and counted[3]:
            return self.env._("Last %s months", counted[3])
        if counted and counted[1] == "last":
            return self.env._("Last %s days", counted[2])
        if counted:
            return self.env._("Next %s days", counted[2])
        # The dates are already understood: 2026-11.
        return names.get(token, text)

    @api.constrains(
        "answer_type",
        "filters",
        "operation",
        "measure",
        "group_by",
        "show",
        "period",
        "date_field",
        "compare_with",
    )
    def _check_query(self):
        if self.env.context.get("install_mode"):
            return
        for query in self:
            data = query.data_model_id
            if not data.is_available or not data._is_allowed():
                continue
            for text in {query.period, query.compare_with} - {False, *periods.BEFORE}:
                query._check_period(text)
            if query.period and not (query.date_field or data.date_field):
                raise ValidationError(
                    self.env._(
                        "Choose the date of the period: this data has no usual one."
                    )
                )
            try:
                query._check(data._get_definition())
            except (ValueError, data_query.QueryError) as error:
                raise ValidationError(
                    self.env._(
                        "«%(name)s»: %(problem)s", name=query.name, problem=error
                    )
                ) from error

    def _check_period(self, text):
        try:
            periods.resolve(text, fields.Date.today())
        except ValueError as error:
            raise ValidationError(
                self.env._(
                    "«%s» is not a period. Write a year (2026), a month (2026-11), a "
                    "day (2026-11-05) or two dates (2026-11-01..2026-11-15).",
                    text,
                )
            ) from error

    def action_restore(self):
        """Forget the changes made by hand and take what the module says."""
        self.ensure_one()
        if not (self.package and self.customized):
            return
        entries = self._read_package("assistant", self.package)["queries"]
        values = self._find_original(entries)
        original = self.with_context(lang=None)
        original._forget_changes()
        original._load_query(self.package.partition("/")[0], values, self.package)
        self._load_translations()

    def _can_run(self, definition):
        """This user can ask it, and its fields exist here."""
        self.ensure_one()
        if not definition["allowed"]:
            return False
        try:
            self._check(definition)
        except (data_query.QueryError, ValueError):
            return False
        return True

    def _check(self, definition):
        """The question, checked against what can be asked about its data."""
        self.ensure_one()
        if self.answer_type == "list":
            data_query.check_shows(definition, self._get_shows())
        return data_query.check_query(definition, self._get_values())

    def _get_shows(self):
        return [name.strip() for name in (self.show or "").split(",") if name.strip()]

    def _get_values(self):
        """The question as the tools of the AI say it."""
        self.ensure_one()
        keys = KEYS if self.answer_type == "list" else FIGURE_KEYS + KEYS
        values = {key: self[key] for key in keys if self[key]}
        return values | {"filters": json.loads(self.filters or "[]")}

    def _run(self):
        """The answer, as the user of the session."""
        self.ensure_one()
        return self._run_with(self.data_model_id)

    def _run_with(self, data):
        """:param data: its data, with the environment of the user who asks"""
        values = self._get_values()
        if self.answer_type == "list":
            values["fields"] = self._get_shows()
            return data._run_find(values, title=self.name)
        return data._run(values, title=self.name)

    def action_try(self):
        """The frog answers it now, with the same card as to the users."""
        self.ensure_one()
        self.env["phyllobit.ai.service"]._check_enabled()
        return {
            "type": "ir.actions.client",
            "tag": "phyllobit_ai_assistant.ask",
            "params": {"code": self.code, "name": self.name},
        }

    def action_open(self):
        """The records of the answer."""
        self.ensure_one()
        return self._run()["action"]

    @api.model
    def _get_catalog(self, menus):
        """The questions that this user can ask, for the browser.

        :param dict menus: the menus of the user (``_get_user_menus``)
        """
        result = []
        known = {}
        # sudo: the configuration of the assistant; the answers are read as the user.
        for query in self.sudo().search([]):
            data = query.data_model_id
            if data not in known:
                available = data.active and data.is_available
                known[data] = available and data.with_env(self.env)._get_definition()
            if not known[data] or not query._can_run(known[data]):
                continue
            menu = menus.get(self._get_menu(data.menu, menus))
            result.append(
                {
                    "code": query.code,
                    "kind": "query",
                    "name": query.name,
                    "keywords": data._lines(query.keywords),
                    "sequence": query.sequence,
                    "models": [data.model_name],
                    "app": menu["app"]["xmlid"] if menu else "",
                    "money": query._is_money(known[data]),
                }
            )
        return result

    def _is_money(self, definition):
        """Its figure is an amount: it does not say how many there are."""
        self.ensure_one()
        is_amount = self.answer_type != "list" and self.operation != "count"
        measure = definition["fields"].get(self.measure) if is_amount else None
        return bool(measure) and measure["type"] == "monetary"

    @api.model
    def _answer(self, code):
        """The answer of one of the questions of the catalogue."""
        if code.startswith(data_query.COUNT):
            return self.env["phyllobit.ai.data_model"]._run_count(code)
        # sudo: only to find it; it is worked out as the user.
        query = self.sudo().search([("code", "=", code)], limit=1)
        if not query or not query.data_model_id.is_available:
            raise AccessError(self.env._("That question isn't available to you."))
        return query._run_with(query.data_model_id.with_env(self.env(su=False)))

    @api.model
    def _load_query(self, module, values, package):
        xml_id = f"{module}.query_{values['code']}"
        existing = self.env.ref(xml_id, raise_if_not_found=False)
        if existing and existing.customized:
            return existing
        data = self.env["phyllobit.ai.data_model"].with_context(active_test=False)
        data = data.search([("code", "=", values["data"])], limit=1)
        return self._load_records(
            [
                {
                    "xml_id": xml_id,
                    "values": {
                        "code": values["code"],
                        "name": values["name"],
                        "keywords": "\n".join(values.get("keywords", [])),
                        "sequence": values.get("sequence", 100),
                        "data_model_id": data.id,
                        "answer_type": "list" if values.get("show") else "figure",
                        "operation": values.get("operation", "count"),
                        "measure": values.get("measure", False),
                        "group_by": values.get("group_by", False),
                        "show": ", ".join(values.get("show", [])),
                        "period": values.get("period", False),
                        "date_field": values.get("date_field", False),
                        "compare_with": values.get("compare_with", False),
                        "filters": json.dumps(
                            values.get("filters", []), ensure_ascii=False
                        ),
                        "order": values.get("order", "most"),
                        "limit": values.get("limit", 10),
                        "package": package,
                    },
                }
            ]
        )
