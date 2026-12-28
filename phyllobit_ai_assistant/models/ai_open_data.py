# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from lxml import etree

from odoo import api, models
from odoo.exceptions import AccessError, UserError

from .. import lib
from ..lib import data_query, names
from ..lib.ai.loop import Result
from ..lib.data_query import QueryError
from .ai_data_model import ATTRIBUTES
from .ai_record import CHATTER

# The code of the data that nobody has prepared: this and the name of its model.
OPEN = "all:"
# Part of the settings can be looked at: nothing else that starts like the closed ones.
READABLE = (
    "ir.cron",
    "ir.module.module",
    "ir.sequence",
    "mail.activity",
    "mail.activity.type",
    "mail.template",
)
CLOSED = ("bus.", "discuss.", "mail.", "sms.", "snailmail.", "iap.")
# What they count by when nobody says another date, the best one first.
DATES = ("invoice_date", "date_order", "date", "scheduled_date", "date_start")
# They say nothing to people.
NOISE = ("id", "sequence", "color", "code_digits", "access_token", "display_name")
NOISE_STARTS = ("message_", "website_message", "activity_exception", "activity_type_i")
MAX_FIELDS = 70
MAX_FOUND = 5


class PhyllobitAiDataModel(models.Model):
    """What nobody has prepared can be asked too: any record that the user can open.

    The data of the packages says what each thing means in a company, and goes
    first. For everything else the AI looks at what there is (``look_into``) and asks
    with the same tools, the same checks and the same permissions.
    """

    _inherit = "phyllobit.ai.data_model"

    @api.model
    def _get_open(self, name):
        """The data of a model as the user sees it, or nothing when it is closed.

        :param name: the name of the model, or its code (``all:res.users``)
        """
        Service = self.env["phyllobit.ai.service"]
        name = str(name or "").removeprefix(OPEN)
        Model = self.env.get(name)
        if Model is None or Model._abstract or Model._transient:
            return self.browse()
        if name.startswith((*Service._get_unreadable_models(), *CLOSED)) and (
            name not in READABLE
        ):
            return self.browse()
        if not Service._is_on("wide") or not self._is_for_user(name):
            return self.browse()
        if not Model.with_env(self.env(su=False)).has_access("read"):
            return self.browse()
        # sudo: only the name that people give to these records.
        label = self.env["ir.model"].sudo()._get(name).name or name
        stored = [key for key, field in Model._fields.items() if field.store]
        return self.new(
            {
                "code": f"{OPEN}{name}",
                "name": label,
                "criterion": self.env._("%s: all the ones you can see", label),
                "model_name": name,
                "domain": "[]",
                "context": "{}",
                "date_field": next(
                    (key for key in (*DATES, "create_date") if key in stored), False
                ),
                "menu": ",".join(self._get_open_menus(name)),
            }
        )

    @api.model
    def _is_for_user(self, name):
        """The administrator has not said that these records are not asked about: with
        their data archived, or kept for other groups."""
        # sudo: the configuration of the assistant. The data is read as the user.
        everything = self.sudo().with_context(active_test=False)
        known = everything.search([("model_name", "=", name)])
        if any(not data.active for data in known):
            return False
        kept = [data for data in known if data.group_ids]
        groups = self.env.user.sudo().groups_id
        return not kept or any(data.group_ids & groups for data in kept)

    @api.model
    def _get_open_menus(self, name):
        """The menus of the user with a list of those records, in their order."""
        result = []
        for xmlid, menu in self.env["phyllobit.ai.service"]._get_user_menus().items():
            if not menu["action"]:
                continue
            # sudo: the action of a menu of the user, as the web client reads it.
            window = self.env.ref(xmlid).sudo().action
            is_list = window and window._name == "ir.actions.act_window"
            if is_list and window.res_model == name:
                result.append(xmlid)
        return result

    # --------------------------------------------------------------- the fields

    def _get_asked_definition(self):
        """Also the fields that nobody has prepared: they are not in the catalogue, but
        the AI can ask for them once it has looked at them."""
        definition = super()._get_asked_definition()
        if self.env["phyllobit.ai.service"]._is_on("wide"):
            known = definition["fields"]
            definition["fields"] = known | {
                name: field | {"is_more": True}
                for name, field in self._get_more_fields(known).items()
            }
        return definition

    def _get_more_fields(self, known):
        """What Odoo has of these records and the user can see, by what it is.

        :param dict known: the fields that are already prepared
        """
        Model = self._get_records_model()
        Service = self.env["phyllobit.ai.service"]
        # Odoo keeps some amounts with a minus: there, the prepared ones have the sign.
        has_opposite = any(field["opposite"] for field in known.values())
        result = {}
        for name, info in Model.fields_get(attributes=ATTRIBUTES).items():
            if (
                name in known
                or name in NOISE
                or name in CHATTER
                or name.startswith(NOISE_STARTS)
                or (has_opposite and name.endswith("_signed"))
                or (Model._name.startswith("ir.") and name == "code")
                or Service._is_private(Model._name, name, info)
            ):
                continue
            field = self._get_plain_definition(info)
            if field["uses"]:
                result[name] = field
        return result

    @api.model
    def _get_plain_definition(self, info):
        """What a field can be used for, only by its type."""
        kind = info["type"]
        is_number = kind in data_query.NUMBERS
        can_search, is_kept = bool(info.get("searchable")), bool(info.get("store"))
        uses = ["show"]
        if kind in data_query.OPERATORS and (can_search or is_number):
            uses.append("filter")
        if is_kept and info.get("groupable") and kind in data_query.GROUPABLE:
            uses.append("group")
        if is_number:
            uses.append("measure")
        result = {
            "type": kind,
            "label": info["string"],
            "uses": uses,
            "opposite": False,
            "searchable": can_search,
            "live": is_number and not is_kept,
        }
        if kind == "selection":
            result["values"] = dict(info.get("selection") or [])
        return result

    def _get_order_of_fields(self):
        """The fields that people see in the screens of these records, first."""
        Model = self._get_records_model()
        window = self._get_window()
        views = {kind: view_id for view_id, kind in window.views} if window else {}
        result = {}
        for kind in ("list", "form", "search"):
            try:
                arch = Model.get_view(views.get(kind) or None, kind)["arch"]
            except (AccessError, UserError, ValueError, KeyError):
                continue
            root = etree.fromstring(arch)
            for node in root.iterdescendants("field"):
                if not any(el.tag == "field" for el in node.iterancestors()):
                    label = node.get("string") or ""
                    result[node.get("name")] = result.get(node.get("name")) or label
        return result

    def _describe(self, about=""):
        """What can be asked about these records, for the AI.

        :param about: words of what is looked for: its fields go first
        """
        definition = self._get_asked_definition()
        seen = self._get_order_of_fields()
        places = {name: number for number, name in enumerate(seen)}

        def order(item):
            name, field = item
            told = f"{field['label']} {name.replace('_', ' ')}"
            likeness = names.score(about, told) if about else 0
            return (-likeness, places.get(name, len(places)))

        everything = sorted(definition["fields"].items(), key=order)
        # An empty label of a view says nothing; one of its own is what people read.
        shown = {
            name: field | {"label": seen.get(name) or field["label"]}
            for name, field in everything[:MAX_FIELDS]
        }
        return lib.ai.prompt.dataset_text(definition | {"fields": shown}), max(
            0, len(everything) - MAX_FIELDS
        )

    # --------------------------------------------------------------- by its name

    @api.model
    def _find_open(self, text):
        """The data that can be what the user says, the closest one first.

        :return: ``[data]``: prepared or not
        """
        exact = self._by_code(text) or self._get_open(text)
        if exact:
            return [exact.with_env(self.env)]
        found = {}

        def add(data, score):
            code = data and data.sudo().code
            if code and score > found.get(code, (None, 0))[1]:
                found[code] = (data, score)

        for data in self._get_all():
            for name in [data.name, *self._lines(data.keywords)]:
                # What is prepared says more than the bare records.
                add(data.with_env(self.env), names.score(text, name) + 0.02)
        menus = self.env["phyllobit.ai.service"]._get_user_menus()
        options = [
            (xmlid, menu["path"].split(" › "))
            for xmlid, menu in menus.items()
            if menu["action"]
        ]
        for xmlid, _path, score in names.rank_menus(text, options):
            # sudo: the action of a menu of the user, as the web client reads it.
            window = self.env.ref(xmlid).sudo().action
            if window and window._name == "ir.actions.act_window":
                add(self._get_open(window.res_model), score)
        # sudo: the names of the models. What is in them is read as the user.
        everything = self.env["ir.model"].sudo().search([("transient", "=", False)])
        labels = [(model.model, model.name) for model in everything]
        for name, _label, score in names.rank(text, labels, 8):
            add(self._get_open(name), score - 0.05)
        ranked = sorted(found.values(), key=lambda item: -item[1])
        return [data for data, score in ranked if score > 0.5][:MAX_FOUND]


class PhyllobitAiService(models.AbstractModel):
    """The tools for what is not in the catalogue."""

    _inherit = "phyllobit.ai.service"

    @api.model
    def _get_data(self, values):
        code = str(values.get("dataset") or "")
        Data = self.env["phyllobit.ai.data_model"]
        if self._is_on("data") and not Data._by_code(code):
            data = Data._get_open(code)
            if data:
                return data
            if code.startswith(OPEN):
                raise QueryError(
                    f"The user has no access to '{code}', or there is nothing like "
                    "that in this Odoo. Look for it by its name with look_into."
                )
        return super()._get_data(values)

    @api.model
    def _tool_look_into(self, values, screen):
        """Which data there is of something, with everything that can be asked of it."""
        what = str(values.get("what") or "").strip()
        if not self._is_on("data") or not self._is_on("wide"):
            raise QueryError("The administrator has turned that off.")
        if not what:
            raise QueryError("Say what you look for.")
        found = self.env["phyllobit.ai.data_model"]._find_open(what)
        allowed = [data for data in found if data._is_allowed()]
        if not allowed:
            raise QueryError(
                f"The user has nothing called '{what}': it is not installed here or "
                "they have no access. Try once with another word, or with the name of "
                "the model of Odoo."
            )
        first, *others = allowed
        text, left = first._describe(str(values.get("about") or ""))
        parts = [text]
        if left:
            parts.append(
                f"… and {left} more fields: say in «about» which one you need."
            )
        if others:
            told = "; ".join(f"{one.sudo().code} ({one.sudo().name})" for one in others)
            parts.append(f"It could also be: {told}")
        return Result("\n".join(parts))
