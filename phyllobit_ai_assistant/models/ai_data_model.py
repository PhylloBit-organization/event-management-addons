# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.safe_eval import safe_eval

from ..lib import data_query, names, periods
from ..lib.guide_schema import menus_of

# What Odoo has to say of each field; only of the ones that the user can read.
ATTRIBUTES = [
    "string",
    "type",
    "selection",
    "help",
    "store",
    "searchable",
    "groupable",
    "relation",
]
# The records that can be the user who asks (_get_mine).
PEOPLE = ("res.users", "res.partner", "hr.employee")
USE_FIELDS = {
    "filter": "can_filter",
    "group": "can_group",
    "measure": "can_measure",
    "show": "can_show",
}


class PhyllobitAiDataModel(models.Model):
    """Something that the assistant can count and add up: the vendor bills, the works…

    What is not here cannot be asked. The permissions are the ones of the user: this
    only says which part of what they already see can be asked for, and what each thing
    means in the company.
    """

    _name = "phyllobit.ai.data_model"
    _inherit = "phyllobit.ai.package.mixin"
    _description = "Data of the Assistant"
    _order = "sequence, id"
    _sql_constraints = [  # noqa: RUF012
        ("code_unique", "UNIQUE(code)", "There is already some data with that code."),
    ]
    _package_prefix = "data_"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(
        required=True,
        copy=False,
        help="Its fixed name: lowercase letters, numbers and «_».",
    )
    criterion = fields.Char(
        required=True,
        translate=True,
        help="What counts and what does not, as the answer will say it: «Vendor bills, "
        "excluding cancelled ones».",
    )
    keywords = fields.Text(
        string="Other Names",
        translate=True,
        help="What users call it, one name per line.",
    )
    sequence = fields.Integer(default=100)
    active = fields.Boolean(default=True)
    model_name = fields.Char(
        string="Model", required=True, help="Technical name: account.move."
    )
    model_label = fields.Char(string="Records", compute="_compute_model_label")
    is_available = fields.Boolean(
        string="Installed",
        compute="_compute_model_label",
        help="The module of these records is installed. Without it, the assistant does "
        "not know this data.",
    )
    domain = fields.Char(
        string="Only the Records",
        required=True,
        default="[]",
        help="The records that count.",
    )
    date_field = fields.Char(
        string="Date",
        help="The field that «this month» or «in November» refer to.",
    )
    can_count = fields.Boolean(
        string="Can Be Counted",
        default=True,
        help="Phyllobit answers «How many vendor bills are there?» by itself. Turn it "
        "off when the number of records says nothing, as with the stock on hand.",
    )
    context = fields.Char(
        required=True,
        default="{}",
        help="The context used to read the records, as in the views. For example, to "
        "show shorter names.",
    )
    menu = fields.Char(
        help="XML ID of the menu where these records are. «See in Odoo» opens its "
        "list. With several, separated by commas, it opens the first one that has a "
        "list of these records.",
    )
    group_ids = fields.Many2many(
        "res.groups",
        string="Groups",
        help="Only users in any of these groups can ask. Empty: whoever can read the "
        "records.",
    )
    field_ids = fields.One2many(
        "phyllobit.ai.data_field", "data_model_id", string="Fields", copy=True
    )
    query_ids = fields.One2many(
        "phyllobit.ai.query", "data_model_id", string="Quick Questions"
    )

    @api.depends("model_name", "date_field")
    def _compute_model_label(self):
        for data in self:
            Model = self.env.get(data.model_name)
            # The date can come from another module: without it, this data is not there.
            data.is_available = Model is not None and (
                not data.date_field or data.date_field in Model._fields
            )
            data.model_label = (
                # sudo: only the name of the model.
                self.env["ir.model"].sudo()._get(data.model_name).name
                if data.is_available
                else False
            )

    @api.constrains("model_name", "domain", "context", "date_field", "field_ids")
    def _check_fields(self):
        """Everything has to exist, if the module is installed."""
        if self.env.context.get("install_mode"):
            # The packages of the modules bring the data of modules that can be missing,
            # and the fields come after (_load_data): the tests check them.
            return
        for data in self:
            problems = data._get_problems()
            if problems:
                raise ValidationError("\n".join(problems))

    def _get_problems(self):
        """What is wrong with this data in this database, in the words of the user."""
        self.ensure_one()
        if self.model_name not in self.env:
            return []
        Model = self.env[self.model_name]
        problems = []
        lines = self.field_ids - self._get_missing_fields()
        domains = [(self.env._("Only the Records"), self.domain)]
        domains += [
            (line.label or line.name, line.domain) for line in lines if line.domain
        ]
        for name, text in domains:
            try:
                # It only checks the fields and the operators: nothing is read.
                Model._where_calc(self._read_domain(text))
            except Exception as error:  # noqa: BLE001 pylint: disable=broad-except
                problems.append(
                    self.env._(
                        "«%(name)s» is not valid: %(problem)s",
                        name=name,
                        problem=str(error)[:200],
                    )
                )
        try:
            self._read_context()
        except Exception as error:  # noqa: BLE001 pylint: disable=broad-except
            problems.append(
                self.env._("The context is not valid: %s", str(error)[:200])
            )
        names = [line.name for line in lines if not line.domain]
        if self.date_field:
            names.append(self.date_field)
        for name in names:
            if name not in Model._fields:
                problems.append(
                    self.env._(
                        "%(model)s has no field «%(field)s».",
                        model=self.model_name,
                        field=name,
                    )
                )
        for line in lines:
            if not line.domain and line.name in Model._fields:
                problems += line._get_problems(Model._fields[line.name])
        return problems

    def _get_missing_fields(self):
        """The fields that the module brings and are of another one that is not here:
        they are not offered, and they are not a mistake of the administrator."""
        known = self.env[self.model_name]._fields
        # sudo: only the administrators of Odoo can read the external identifiers.
        xmlids = self.field_ids.sudo().get_external_id()
        return self.field_ids.filtered(
            lambda line: (
                xmlids.get(line.id, "").endswith(f"__{line.name}")
                and not (
                    self._has_fields_of(line.domain)
                    if line.domain
                    else line.name in known
                )
            )
        )

    def _get_package_records(self):
        return [self, self.field_ids]

    def action_restore(self):
        """Forget the changes made by hand and take what the module says."""
        self.ensure_one()
        if not (self.package and self.customized):
            return
        entries = self._read_package("assistant", self.package)["data"]
        values = self._find_original(entries)
        keep = {field["name"] for field in values["fields"]}
        original = self.with_context(lang=None)
        original.field_ids.filtered(lambda line: line.name not in keep).unlink()
        original._forget_changes()
        original._load_data(self.package.partition("/")[0], values, self.package)
        self._load_translations()

    def action_see_records(self):
        """The records that count, to check that they are the right ones."""
        self.ensure_one()
        return self._get_action(self._get_base_domain())

    # -------------------------------------------------------- what can be asked

    @api.model
    def _get_all(self):
        """Everything that is installed, also what this user cannot ask about."""
        # sudo: the configuration of the assistant. The data is read as the user.
        everything = self.sudo().search([])
        return everything.filtered("is_available")

    @api.model
    def _by_code(self, code):
        # sudo: the same as above.
        data = self.sudo().search([("code", "=", code)], limit=1)
        return data.filtered("is_available")

    @api.model
    def _by_name(self, text):
        """The data that the user calls like that: «reunión», «agenda»."""
        # sudo: the same as above.
        everything = self.sudo().search([]).filtered("is_available")
        best = {}
        for data in everything:
            options = [
                (data, name) for name in [data.name, *self._lines(data.keywords)]
            ]
            for _data, name, score in names.rank(text, options, 1):
                best[data] = (data, name, score)
        found = names.only_one(sorted(best.values(), key=lambda item: -item[2]))
        return found[0] if found else self.browse()

    def _get_records_model(self):
        """The model of the data as the user of the session, never with ``sudo``."""
        env = self.env(su=False)
        tz = env.context.get("tz") or env.user.tz or "UTC"
        context = {**self._read_context(), "tz": tz, "active_test": True}
        return env[self.sudo().model_name].with_context(**context)

    def _read_context(self):
        self.ensure_one()
        return dict(safe_eval(self.sudo().context or "{}"))

    def _is_allowed(self):
        self.ensure_one()
        groups = self.sudo().group_ids
        if groups and not groups & self.env.user.sudo().groups_id:
            return False
        return self._get_records_model().has_access("read")

    def _get_base_domain(self):
        self.ensure_one()
        return self._read_domain(self.sudo().domain)

    @api.model
    def _read_domain(self, text):
        """A domain as the filters of the views write it: ``uid``, ``context_today()``
        and ``relativedelta`` are there too."""
        names = {
            "uid": self.env.uid,
            "context_today": lambda: fields.Date.context_today(self),
            "relativedelta": relativedelta,
        }
        return list(safe_eval(text or "[]", names))

    def _get_definition(self):
        """What can be asked, in the format of :mod:`data_query`, as the user."""
        self.ensure_one()
        data = self.sudo()
        result = {
            "code": data.code,
            "name": data.name,
            "criterion": data.criterion,
            "keywords": self._lines(data.keywords),
            "allowed": self._is_allowed(),
            "date": "",
            "fields": {},
        }
        if not result["allowed"]:
            return result
        names = {*data.field_ids.mapped("name"), data.date_field} - {False}
        infos = self._get_records_model().fields_get(list(names), ATTRIBUTES)
        if data.date_field in infos:
            result["date"] = data.date_field
        for line in data.field_ids:
            info = infos.get(line.name)
            if line.domain:
                if self._has_fields_of(line.domain):
                    result["fields"][line.name] = line._get_condition_definition()
            elif info:
                result["fields"][line.name] = line._get_definition(info)
        return result

    def _get_choices(self):
        """What the form of a quick question offers about this data, by its names.

        :return: what :func:`data_query.choices` says, with the words of the user, or
            ``False`` when this user cannot ask about it
        """
        self.ensure_one()
        definition = self._get_definition()
        if not definition["allowed"]:
            return False
        Model = self._get_records_model()
        result = data_query.choices(definition)
        for name, field in result["fields"].items():
            words = self._get_operator_names(field["type"])
            field["operators"] = [[key, words[key]] for key in field["operators"]]
            relation = Model._fields[name].comodel_name if name in Model._fields else ""
            field["relation"] = relation or ""
            field["is_person"] = relation in PEOPLE
        result["groups"].append([data_query.EACH, self.env._("Each record")])
        Query = self.env["phyllobit.ai.query"]
        date = definition["date"]
        usual = definition["fields"].get(date, {}).get("label")
        usual = usual or (date and self._get_label(date))
        return result | {
            "units": [
                ["day", self.env._("by day")],
                ["week", self.env._("by week")],
                ["month", self.env._("by month")],
                ["quarter", self.env._("by quarter")],
                ["year", self.env._("by year")],
            ],
            "periods": [[text, Query._tell_period(text)] for text in periods.OFFERED],
            "compare": [
                ["previous", self.env._("The period just before")],
                ["year_before", self.env._("The same period a year earlier")],
            ],
            "usual_date": self.env._("%s (the usual one)", usual) if usual else "",
        }

    @api.model
    def _get_operator_names(self, kind):
        """How each operator is said for a type of field."""
        is_date = kind in data_query.DATES
        return {
            "is": self.env._("is"),
            "is_not": self.env._("is not"),
            "contains": self.env._("contains"),
            "more": self.env._("is after") if is_date else self.env._("is more than"),
            "at_least": (
                self.env._("is on or after") if is_date else self.env._("is at least")
            ),
            "less": self.env._("is before") if is_date else self.env._("is less than"),
            "at_most": (
                self.env._("is on or before") if is_date else self.env._("is at most")
            ),
            "in_period": self.env._("is in"),
            "filled": self.env._("has a value"),
            "empty": self.env._("is empty"),
        }

    def _has_fields_of(self, text):
        """The fields of a condition exist here: they can come from other modules."""
        known = self.env[self.sudo().model_name]._fields
        try:
            domain = self._read_domain(text)
            names = [str(leaf[0]) for leaf in domain if not isinstance(leaf, str)]
        except (SyntaxError, TypeError, ValueError, IndexError):
            # It is not a domain: whoever writes it is told so (_get_problems).
            return True
        return all(name.partition(".")[0] in known for name in names)

    @api.model
    def _lines(self, text):
        return [line.strip() for line in (text or "").splitlines() if line.strip()]

    # ---------------------------------------------------- packages of modules

    @api.model
    def _load_data_files(self, module, names):
        """Load what a module brings: ``data/assistant/<name>.json``.

        Called from an XML data file, as the guides. Each record has its XML ID.
        """
        for name in names:
            package = f"{module}/{name}"
            content = self._read_package("assistant", package)
            for data in content.get("data", []):
                self._load_data(module, data, package)
            for query in content.get("queries", []):
                self.env["phyllobit.ai.query"]._load_query(module, query, package)
            questions = content.get("questions", [])
            self.env["phyllobit.ai.question"]._load_questions(module, name, questions)

    @api.model
    def _load_data(self, module, values, package):
        xml_id = f"{module}.data_{values['code']}"
        existing = self.env.ref(xml_id, raise_if_not_found=False)
        if existing and existing.customized:
            return existing
        groups = self.env["res.groups"]
        for group in values.get("groups", []):
            groups |= self.env.ref(group, raise_if_not_found=False) or groups
        record = self._load_records(
            [
                {
                    "xml_id": xml_id,
                    "values": {
                        "code": values["code"],
                        "name": values["name"],
                        "criterion": values["criterion"],
                        "keywords": "\n".join(values.get("keywords", [])),
                        "sequence": values.get("sequence", 100),
                        "model_name": values["model"],
                        "domain": repr(values.get("domain", [])),
                        "context": repr(values.get("context", {})),
                        "date_field": values.get("date", False),
                        "can_count": values.get("countable", True),
                        "menu": ", ".join(menus_of(values.get("menu"))) or False,
                        "group_ids": [Command.set(groups.ids)],
                        "package": package,
                    },
                }
            ]
        )
        self.env["phyllobit.ai.data_field"]._load_records(
            [
                {
                    "xml_id": f"{xml_id}__{field['name']}",
                    "values": {
                        "data_model_id": record.id,
                        "sequence": 10 * (index + 1),
                        "name": field["name"],
                        "label": field.get("label", False),
                        "domain": field.get("domain", False),
                        "is_opposite": field.get("opposite", False),
                        **{
                            name: use in field.get("uses", "filter").split()
                            for use, name in USE_FIELDS.items()
                        },
                    },
                }
                for index, field in enumerate(values["fields"])
            ]
        )
        return record


class PhyllobitAiDataField(models.Model):
    """A field that can be used in the questions, and what for.

    Or something that the company says with one word and no field of Odoo has: «late»,
    «in progress». It is a name with its own domain.
    """

    _name = "phyllobit.ai.data_field"
    _inherit = "phyllobit.ai.package.texts"
    _description = "Field of the Data of the Assistant"
    _order = "sequence, id"

    data_model_id = fields.Many2one(
        "phyllobit.ai.data_model", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Field", required=True, help="Its technical name.")
    label = fields.Char(
        translate=True,
        help="What the assistant calls it. Empty: the name it has in Odoo.",
    )
    domain = fields.Char(
        string="Condition",
        help="For words that the company uses and are not a field, such as «late»: the "
        "records they refer to, written as an Odoo domain.",
    )
    can_filter = fields.Boolean(string="Filter", default=True)
    can_group = fields.Boolean(string="Split By")
    can_measure = fields.Boolean(string="Add Up")
    can_show = fields.Boolean(string="Show", default=True)
    is_opposite = fields.Boolean(
        string="Change of Sign",
        help="Odoo stores the amounts of vendor bills with a minus sign.",
    )

    def _mark_customized(self):
        self.data_model_id._mark_customized()

    def _get_problems(self, field):
        """:param field: the field of Odoo"""
        self.ensure_one()
        problems = []
        is_number = field.type in data_query.NUMBERS
        if self.can_measure and not is_number:
            problems.append(
                self.env._("«%s» cannot be added up: it is not a number.", self.name)
            )
        if self.can_group and not (field.store and field.type in data_query.GROUPABLE):
            problems.append(self.env._("A figure cannot be split by «%s».", self.name))
        if self.can_filter and not (field.store or field.search or is_number):
            problems.append(self.env._("«%s» cannot be a filter.", self.name))
        return problems

    def _get_condition_definition(self):
        self.ensure_one()
        return {
            "type": data_query.CONDITION,
            "label": self.label or self.name,
            "uses": ["filter"],
            "opposite": False,
            "domain": self.domain,
        }

    def _get_definition(self, info):
        """:param dict info: what ``fields_get`` says to the user"""
        self.ensure_one()
        uses = [use for use, name in USE_FIELDS.items() if self[name]]
        is_number = info["type"] in data_query.NUMBERS
        if not info.get("searchable"):
            # Odoo works it out for each record: its numbers can be added up as well.
            kept = ("filter", "measure", "show") if is_number else ("show",)
            uses = [use for use in uses if use in kept]
        result = {
            "type": info["type"],
            "label": self.label or info["string"],
            "uses": uses,
            "opposite": self.is_opposite,
            "searchable": bool(info.get("searchable")),
            "live": is_number and not info.get("store"),
        }
        if info["type"] == "selection":
            result["values"] = dict(info["selection"])
        return result
