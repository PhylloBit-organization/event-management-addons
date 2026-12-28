# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import api, models
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from odoo.tools import str2bool

from ..lib.data_query import QueryError, TooMuch

USER_GROUP = "phyllobit_ai_assistant.group_user"
MANAGER_GROUP = "phyllobit_ai_assistant.group_manager"


class PhyllobitAiService(models.AbstractModel):
    """What the browser asks the assistant for.

    Everything runs as the user of the session, with the same permissions and
    companies. ``sudo()`` is only used for the settings of the assistant and for its
    own log, never for the data of the company.
    """

    _name = "phyllobit.ai.service"
    _description = "Assistant Service"

    @api.model
    def _get_setting(self, name):
        """A parameter of the assistant. Without it, the setting is off."""
        # sudo: a user cannot read the parameters, and these ones are not secret.
        params = self.env["ir.config_parameter"].sudo()
        return params.get_param(f"phyllobit_ai_assistant.{name}", "")

    @api.model
    def _get_number_setting(self, name):
        try:
            return float(self._get_setting(name) or 0)
        except ValueError:
            return 0.0

    @api.model
    def _is_on(self, name):
        return str2bool(self._get_setting(name), False)

    @api.model
    def _is_enabled(self):
        """The assistant is on, and it is for this user."""
        return self._is_on("enabled") and self.env.user.has_group(USER_GROUP)

    @api.model
    def _check_enabled(self):
        if not self._is_enabled():
            raise AccessError(self.env._("The assistant isn't available to you."))

    @api.model
    def _get_session_info(self):
        """What the web client has to know before it loads anything."""
        return {
            "enabled": True,
            # Without them the chat answers with its guides, and says no more.
            "ai": self._has_ai(),
            # An order («prepare an invoice…») is for the AI; without this, for a guide.
            "fill": self._is_on("fill"),
            # Who keeps the guides can record them.
            "manager": self.env.user.has_group(MANAGER_GROUP),
            "threshold": self._get_number_setting("threshold") or 0.7,
        }

    @api.model
    def _get_user_menus(self):
        """The menus that the web client shows to the user, by XML ID.

        :return: ``{xmlid: {"id", "name", "path", "action", "app": {"xmlid", "name"}}}``
        """
        debug = request.session.debug if request else ""
        menus = self.env["ir.ui.menu"].load_menus(debug)
        parents = {
            child: menu_id
            for menu_id, menu in menus.items()
            for child in menu["children"]
            if menu_id != "root"
        }
        result = {}
        for menu_id, menu in menus.items():
            if menu_id == "root" or not menu["xmlid"]:
                continue
            path, current = [menu["name"]], menu_id
            while current in parents:
                current = parents[current]
                path.insert(0, menus[current]["name"])
            app = menus[menu["app_id"]]
            result[menu["xmlid"]] = {
                "id": menu_id,
                "name": menu["name"],
                "path": " › ".join(path),
                "action": bool(menu["action"]),
                "app": {"xmlid": app["xmlid"], "name": app["name"]},
            }
        return result

    @api.model
    def _get_catalog(self):
        """What the browser loads once, the first time it needs it."""
        self._check_enabled()
        queries, counts = [], []
        if self._is_on("data"):
            queries = self.env["phyllobit.ai.query"]._get_catalog(
                self._get_user_menus()
            )
            counts = self.env["phyllobit.ai.data_model"]._get_counts()
        return {
            "guides": self.env["phyllobit.ai.guide"]._get_catalog(),
            "queries": queries,
            "counts": counts,
            "about": self._get_about(),
        }

    @api.model
    def _run_query(self, code):
        """The answer of a quick question: a card, without the AI."""
        self._check_enabled()
        try:
            return self.env["phyllobit.ai.query"]._answer(code)
        except TooMuch as error:
            raise UserError(
                self.env._(
                    "There is too much data to work that out now. Ask me with dates."
                )
            ) from error
        except QueryError as error:
            # Its data has changed: whoever keeps it has to look at it.
            raise UserError(
                self.env._("That question no longer works: %s", error)
            ) from error

    @api.model
    def _track_run(self, event, run_id, values):
        """Write down a guide of the user: it starts, it ends or it is rated.

        :return: the ID of the run when it starts
        """
        self._check_enabled()
        Run = self.env["phyllobit.ai.guide.run"]
        if event == "start":
            return Run._start_run(**values)
        if event == "end":
            Run._end_run(run_id, **values)
        elif event == "rate":
            Run._rate_run(run_id, **values)
        return False

    @api.model
    def _track_question(self, event, log_id, values):
        """Write down a question that the browser has answered, or its rating.

        :return: the ID of the question when it is new
        """
        self._check_enabled()
        Log = self.env["phyllobit.ai.log"]
        if event == "ask":
            return Log._write_down_local(**values)
        if event == "rate":
            Log._rate(log_id, **values)
        return False
