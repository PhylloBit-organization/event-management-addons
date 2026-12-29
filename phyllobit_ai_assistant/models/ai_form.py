# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import re

from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import plaintext2html
from odoo.tools.misc import formatLang

from .. import lib
from ..lib.ai.loop import Result
from ..lib.data_query import FALSE, NUMBERS, QueryError
from ..lib.guide_schema import menus_of
from .ai_data_query import ME

ATTRIBUTES = ["string", "type", "selection", "relation"]
MAX_COLUMNS = 15
MAX_TOLD = 120
# How much the name of a menu has to be the one that is said to start something there.
SAME_MENU = 0.6
BANK_ACCOUNT = "res.partner.bank"
# Their messages and activities are written as any other form, and only the user sends
# them; the rest of that kind are settings.
OPEN_MODELS = ("mail.activity", "mail.activity.schedule", "mail.compose.message")
# A new user is prepared as well, but never what they will be able to do.
USERS = "res.users"
RIGHTS = re.compile(
    r"groups|^sel_|^in_group|password|totp|api_key|compan|^share$|^active$|role"
)


class PhyllobitAiService(models.AbstractModel):
    """The forms that the assistant fills in for the user.

    Nothing is saved here: the AI says what to write, it is checked as the user, and the
    browser writes it in the form that the user has in front, with the same rules as if
    they typed it. Only they save it.
    """

    _inherit = "phyllobit.ai.service"

    @api.model
    def _get_closed_models(self):
        """What is never filled in, by the start of the name of its model: the settings,
        the permissions and the payments."""
        return (
            "account.bank.statement",
            "account.payment",
            "auth",
            "base.",
            "base_",
            "bus.",
            "ir.",
            "mail.",
            "payment.",
            "phyllobit.ai.",
            "res.company",
            "res.config",
            "res.groups",
            BANK_ACCOUNT,
            "res.users.",
        )

    @api.model
    def _is_closed(self, model):
        return model not in OPEN_MODELS and model.startswith(self._get_closed_models())

    # ------------------------------------------------------------- a new record

    @api.model
    def _tool_new_record(self, values, screen):
        """Open an empty form: the browser does it and the conversation goes on."""
        if not self._is_on("fill"):
            raise QueryError("The administrator has turned that off.")
        what = str(values.get("what") or "").strip()
        menus = self._get_user_menus()
        xmlid = self._find_start(what, menus)
        act = {"kind": "new", "xmlid": xmlid, "name": menus[xmlid]["name"]}
        return Result("Opened.", act=act)

    @api.model
    def _find_start(self, what, menus):
        """The menu where the user starts a record of something.

        :param what: the code of some data or the name of a menu
        :param dict menus: the menus of the user (``_get_user_menus``)
        :return: its XML ID
        """
        Data = self.env["phyllobit.ai.data_model"]
        data = Data._by_code(what)
        if not data:
            # By the name of its model: any of the places where it can be started.
            places = Data._get_open_menus(what.removeprefix("all:"))
            places = [xmlid for xmlid in places if self._can_start(xmlid)]
            if places:
                return self._choose_start(what, places, menus)
            data = Data._by_name(what)
        for xmlid in menus_of(data.menu):
            if xmlid in menus and self._can_start(xmlid):
                return xmlid
        options = [
            (xmlid, menu["path"].split(" › "))
            for xmlid, menu in menus.items()
            if menu["action"]
        ]
        # «Meeting Types» is not the place of a meeting: its own name has to be said.
        found = [
            item
            for item in lib.names.rank_menus(data.name or what, options)
            if item[2] >= SAME_MENU and self._can_start(item[0])
        ]
        one = lib.names.only_one(found)
        if one:
            return one[0]
        if found:
            options = "; ".join(path for _xmlid, path, _score in found)
            raise QueryError(
                f"Several places can be that one, call it again with one of: {options}"
            )
        raise QueryError(
            f"The user cannot start a new record of '{what}': they may have no "
            "permission, or it is made from another place. Say so, and offer the guide "
            "or the menu that comes closest."
        )

    @api.model
    def _choose_start(self, what, places, menus):
        """One of the menus that have the same records: they start different things
        when they do it with other values, as an invoice and a bill."""
        kinds = {}
        for xmlid in places:
            # sudo: the action of a menu of the user, as the web client reads it.
            window = self.env.ref(xmlid).sudo().action
            context = self.env["phyllobit.ai.data_model"]._get_window_context(window)
            values = {
                key: value
                for key, value in context.items()
                if key.startswith("default_")
            }
            kinds.setdefault(str(sorted(values.items(), key=str)), xmlid)
        if len(kinds) == 1:
            return places[0]
        options = "; ".join(menus[xmlid]["path"] for xmlid in kinds.values())
        raise QueryError(
            f"'{what}' is started in several places, call it again with one of: "
            f"{options}"
        )

    @api.model
    def _can_start(self, xmlid):
        """This user can start a record in that menu, and it has a form."""
        # sudo: the action of a menu of the user, as the web client reads it.
        window = self.env.ref(xmlid).sudo().action
        if not window or window._name != "ir.actions.act_window":
            return False
        Model = self.env.get(window.res_model)
        if Model is None or Model._abstract or Model._transient:
            return False
        if self._is_closed(Model._name) or not Model.has_access("create"):
            return False
        context = self.env["phyllobit.ai.data_model"]._get_window_context(window)
        views = {kind: view_id for view_id, kind in window.views}
        if "form" not in views or not context.get("create", True):
            return False
        Model = Model.with_context(**context)
        starts = {
            kind: self._starts_here(Model, views[kind], kind)
            for kind in ("list", "kanban", "form")
            if kind in views
        }
        # A list that is only to look at has no button to add anything.
        return starts.pop("form") and (not starts or any(starts.values()))

    @api.model
    def _starts_here(self, Model, view_id, kind):
        root = etree.fromstring(Model.get_view(view_id, kind)["arch"])
        return root.get("create", "1").lower() not in FALSE

    # ------------------------------------------------------- what can be written

    @api.model
    def _get_open_id(self, screen):
        """The record that is open, or 0 when it is new or there is none."""
        res_id = screen.get("res_id")
        return res_id if type(res_id) is int else 0

    @api.model
    def _get_form_model(self, screen):
        """The model of the form that is open, when the assistant can write in it."""
        name = str(screen.get("model") or "")
        is_form = screen.get("view") == "form" and self._is_on("fill")
        if not is_form or name not in self.env or self._is_closed(name):
            return None
        Model = self.env[name]
        if Model._abstract:
            return None
        res_id = self._get_open_id(screen)
        if name == USERS and res_id:
            # The access of somebody who is already here is only changed by hand.
            return None
        record = Model.browse(res_id).exists() if res_id else Model
        return Model if record.has_access("write" if res_id else "create") else None

    @api.model
    def _get_parts(self, screen):
        """Also what each field takes, in the ones that can be written."""
        parts = super()._get_parts(screen)
        Model = self._get_form_model(screen)
        if Model is None:
            return parts
        writable = [
            part
            for part in parts
            if part["kind"] == "field"
            and part["name"]
            and not part["readonly"]
            and not (Model._name == USERS and RIGHTS.search(part["name"]))
        ]
        infos = Model.fields_get([part["name"] for part in writable], ATTRIBUTES)
        for part in writable:
            info = infos.get(part["name"])
            part.update(self._get_fillable(info, part["columns"]) if info else {})
        return parts

    @api.model
    def _get_fillable(self, info, columns=None):
        """What a field takes, for :mod:`lib.forms`; nothing when it is not written from
        here, as a bank account."""
        relation = info.get("relation") or ""
        if relation == BANK_ACCOUNT:
            return {}
        result = {
            "info": {
                "type": info["type"],
                "options": info.get("selection") or [],
                "relation": relation,
            }
        }
        if info["type"] == "one2many" and not self._is_closed(relation):
            result["columns"] = self._get_columns(relation, columns)
        is_fillable = lib.forms.is_fillable(result["info"], result.get("columns", ()))
        return result if is_fillable else {}

    @api.model
    def _get_columns(self, relation, columns):
        """The columns of a list of lines that can be written.

        :param columns: the ones that the browser sees: ``[{"name", "label",
            "required"}]``
        """
        Related = self.env[relation]
        columns = columns if isinstance(columns, list) else []
        columns = [column for column in columns if isinstance(column, dict)]
        columns = lib.forms.without_templates(columns)
        if not Related.has_access("create"):
            return []
        names = [str(column.get("name")) for column in columns[:MAX_COLUMNS]]
        infos = Related.fields_get(names, ATTRIBUTES)
        result = []
        for name, column in zip(names, columns, strict=False):
            fillable = self._get_fillable(infos[name]) if name in infos else {}
            if not fillable:
                continue
            label = str(column.get("label") or infos[name]["string"])
            result.append(
                {
                    "ref": f"c{len(result) + 1}",
                    "name": name,
                    "label": label[:60],
                    "required": bool(column.get("required")),
                    "info": fillable["info"],
                }
            )
        return result

    # ------------------------------------------------------------- what is written

    @api.model
    def _tool_fill_form(self, values, screen):
        """Check what the AI gives for the form that is open; the browser writes it."""
        if self._get_form_model(screen) is None:
            raise QueryError(
                "There is no form open that you can write in. Open an empty one with "
                "new_record, or a record that exists with open_record."
            )
        parts = {part["ref"]: part for part in self._get_parts(screen)}
        problems = []
        act = {
            "kind": "fill",
            "fields": self._fill_fields(parts, values.get("fields"), problems),
            "lines": self._fill_lines(parts, values.get("lines"), problems),
        }
        if problems:
            raise QueryError(
                "Nothing is written yet. Mend this and call it again with everything, "
                "or leave out what cannot be known and tell the user:\n"
                + "\n".join(f"- {problem}" for problem in problems)
            )
        if not act["fields"] and not act["lines"]:
            raise QueryError("There is nothing to write: ask the user for it.")
        return Result(self._tell_written(act), act=act)

    @api.model
    def _tell_written(self, act):
        """What is going to be written, in words: the figures that the AI can say."""
        lines = [f"{item['label']}: {item['told']}" for item in act["fields"]]
        for item in act["lines"]:
            for row in item["rows"]:
                cells = [f"{cell['label']}: {cell['told']}" for cell in row["cells"]]
                lines.append(f"{item['label']}: {'; '.join(cells)}")
        return "\n".join(lines)

    @api.model
    def _fill_fields(self, parts, items, problems):
        """
        :param problems: a list where what is wrong is added, all of it at once
        :return: ``[{"ref", "name", "label", "value", "told"}]``
        """
        result = []
        for item in items or []:
            item = item if isinstance(item, dict) else {}
            ref = str(item.get("ref"))
            part = parts.get(ref) or {"label": ""}
            try:
                if part.get("columns"):
                    raise QueryError("it is a list, it goes in «lines»")
                if not part.get("info"):
                    raise QueryError("it is no field that you can write in")
                written = self._get_written(
                    part["info"], item.get("value"), part["domain"]
                )
            except QueryError as error:
                problems.append(f"{ref} {part['label']}: {error}")
                continue
            names = {"ref": ref, "name": part["name"], "label": part["label"]}
            result.append(names | written)
        return result

    @api.model
    def _fill_lines(self, parts, items, problems):
        """
        :return: ``[{"ref", "name", "label", "rows": [{"line", "cells": [{"name",
            "label", "value", "told"}]}]}]``; line 0 is a new one
        """
        result = []
        for item in items or []:
            item = item if isinstance(item, dict) else {}
            ref = str(item.get("ref"))
            part = parts.get(ref) or {"label": ""}
            try:
                if not part.get("columns"):
                    raise QueryError("it is no list that you can write in")
                asked = lib.forms.read_rows(
                    item.get("rows"), part["columns"], len(part["rows"])
                )
            except QueryError as error:
                problems.append(f"{ref} {part['label']}: {error}")
                continue
            rows = []
            for number, (line, values) in enumerate(asked, 1):
                cells = []
                for column, value in values:
                    try:
                        written = self._get_written(column["info"], value)
                    except QueryError as error:
                        problems.append(
                            f"{ref} {part['label']}, row {number}, {column['ref']} "
                            f"{column['label']}: {error}"
                        )
                        continue
                    names = {"name": column["name"], "label": column["label"]}
                    cells.append(names | written)
                rows.append({"line": line, "cells": cells})
            names = {"ref": ref, "name": part["name"], "label": part["label"]}
            result.append(names | {"rows": rows})
        return result

    @api.model
    def _get_written(self, info, value, domain=None):
        """What the browser writes in a field and how the user reads it.

        :param domain: the records that the field takes, as the browser says
        :return: ``{"value", "told"}``: a record is ``[id, name]``, and a date and time
            is the one of the clock of the user, as they read it on the screen
        """
        Data = self.env["phyllobit.ai.data_model"]
        kind = info["type"]
        value = lib.forms.check(info, value, fields.Date.context_today(self))
        if kind == "many2one":
            value = self._find_related(info["relation"], value, domain)
            told = value[1]
        elif kind == "many2many":
            value = [
                self._find_related(info["relation"], name, domain) for name in value
            ]
            told = ", ".join(name for _key, name in value)
        elif kind == "datetime":
            told = f"{Data._tell_day(value.date())}, {value:%H:%M}"
            value = fields.Datetime.to_string(value)
        elif kind == "date":
            told = Data._tell_day(value)
            value = fields.Date.to_string(value)
        elif kind == "boolean":
            told = self.env._("yes") if value else self.env._("no")
        elif kind == "selection":
            told = str(dict(info["options"])[value])
        elif kind in NUMBERS:
            told = self._tell_exactly(value, kind)
        else:
            told = " ".join(value.split())
            value = str(plaintext2html(value)) if kind == "html" else value
        is_long = len(told) > MAX_TOLD
        return {"value": value, "told": f"{told[:MAX_TOLD]}…" if is_long else told}

    @api.model
    def _tell_exactly(self, value, kind):
        """A number with all its decimals: what is written is not rounded."""
        decimals = len(f"{value:.6f}".rstrip("0").partition(".")[2])
        least = 2 if kind == "monetary" else 0
        return formatLang(self.env, value, digits=max(decimals, least))

    @api.model
    def _find_related(self, relation, text, domain=None):
        """The record that is said, among the ones that the field takes: ``[id, name]``.

        :raise QueryError: when there is none, or several can be the one
        """
        Data = self.env["phyllobit.ai.data_model"]
        Related = self.env[relation]
        mine = Data._get_mine(Related) if text.lower() in ME else Related
        if mine:
            return [mine.id, mine.sudo().display_name]
        domain = self._read_browser_domain(Related, domain)
        try:
            with Data._read_only():
                found = Data._look_for(Related, text, domain)
                if not found and domain and Data._look_for(Related, text):
                    raise QueryError(
                        f"'{text}' exists, but this field does not take it"
                    )
        except AccessError as error:
            raise QueryError("the user cannot see those records") from error
        return list(Data._choose(text, found, Related))

    @api.model
    def _read_browser_domain(self, Model, domain):
        """A domain that comes from the browser, or none when it is not right: it only
        makes the search shorter, and the search is the one of the user."""
        try:
            Model._where_calc(domain or [])
        except Exception:  # noqa: BLE001 pylint: disable=broad-except
            return []
        return domain or []
