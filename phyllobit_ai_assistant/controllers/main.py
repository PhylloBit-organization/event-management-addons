# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import http
from odoo.http import request


class PhyllobitAiController(http.Controller):
    """The routes of the assistant: all of them run as the user of the session."""

    @http.route("/phyllobit_ai/catalog", type="json", auth="user")
    def catalog(self):
        return request.env["phyllobit.ai.service"]._get_catalog()

    def _set_companies(self, companies):
        """The figures are the ones of the companies chosen in the top bar. Odoo checks
        that they are of the user."""
        if companies:
            request.update_context(
                allowed_company_ids=[int(company) for company in companies]
            )

    @http.route("/phyllobit_ai/chat", type="json", auth="user")
    def chat(
        self, question, conversation="", screen=None, companies=None, follows=None
    ):
        """A question that the browser could not answer by itself.

        :param follows: the ID of the answer that has opened a form for it: now it goes
            on, with that form on the screen
        """
        self._set_companies(companies)
        return request.env["phyllobit.ai.service"]._answer(
            question, conversation, screen, follows
        )

    @http.route("/phyllobit_ai/query", type="json", auth="user")
    def query(self, code, companies=None):
        """A quick question: its figure, without the AI."""
        self._set_companies(companies)
        return request.env["phyllobit.ai.service"]._run_query(code)

    @http.route("/phyllobit_ai/log", type="json", auth="user")
    def log(self, event, log_id=None, values=None):
        """A question answered in the browser, or what the user thinks of an answer."""
        return request.env["phyllobit.ai.service"]._track_question(
            event, log_id, values or {}
        )

    @http.route("/phyllobit_ai/run", type="json", auth="user")
    def run(self, event, run_id=None, values=None):
        """The browser says that a guide starts, ends or is rated."""
        return request.env["phyllobit.ai.service"]._track_run(
            event, run_id, values or {}
        )
