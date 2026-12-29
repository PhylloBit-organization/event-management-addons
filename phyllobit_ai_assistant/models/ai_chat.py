# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import logging

from odoo import api, fields, models

from .. import lib

_logger = logging.getLogger(__name__)

# What somebody can paste: an e-mail, the lines of an order…
MAX_QUESTION = 4000
# From here on it is not a quick question.
LONG_QUESTION = 400
# The two levels of the settings: each one has its model in a parameter.
LEVELS = ("basic", "advanced")
# How much it thinks: a wrong answer costs the user more than two seconds. A parameter
# («effort») changes it. The room is for what it thinks as well: a short one cuts the
# answer, and only what is used is paid.
EFFORT = "high"
EFFORTS = ("low", "medium", "high", "xhigh")
MAX_TOKENS = 12000


class PhyllobitAiService(models.AbstractModel):
    """The chat: a question of the user, the AI with its tools and the answer.

    The router of the browser comes first: only what it does not know gets here.
    """

    _inherit = "phyllobit.ai.service"

    # ------------------------------------------------------------- whether it can

    @api.model
    def _get_key_parameters(self):
        """Where the key can be, its own one first.

        A module that already has a key for the same provider adds its parameter, so
        that nobody has to write it twice.
        """
        return ["phyllobit_ai_assistant.api_key", "ai_bill_reader.api_key"]

    @api.model
    def _get_api_key(self):
        # sudo: the key never leaves the server, and no user can read it.
        params = self.env["ir.config_parameter"].sudo()
        for name in self._get_key_parameters():
            key = (params.get_param(name) or "").strip()
            if key:
                return key
        return ""

    @api.model
    def _get_level(self):
        level = self._get_setting("level")
        return level if level in LEVELS else "basic"

    @api.model
    def _get_model_name(self):
        """The model of the level: a parameter, to change it when there is a new one."""
        return self._get_setting(f"model_{self._get_level()}")

    @api.model
    def _why_no_ai(self, is_test=False):
        """ "" when the AI can answer this user, or the reason why it cannot.

        :param is_test: the quota of the user does not count
        """
        if not self._is_on("ai"):
            return "off"
        if not self._get_api_key() or not self._get_model_name():
            return "no_key"
        limit = self._get_number_setting("monthly_limit")
        Log = self.env["phyllobit.ai.log"]
        if limit and Log._get_month_cost() >= limit:
            return "limit"
        quota = self._get_number_setting("daily_quota")
        if quota and not is_test and Log._count_today() >= quota:
            return "quota"
        return ""

    @api.model
    def _has_ai(self):
        """The AI is set up, even if this user has no questions left for today."""
        is_ready = self._get_api_key() and self._get_model_name()
        return self._is_on("ai") and bool(is_ready)

    @api.model
    def _get_about(self):
        """What the assistant says of itself: the AI that it uses and what is kept."""
        model = self._get_model_name() if self._has_ai() else ""
        return {
            "model": lib.ai.pricing.label(model),
            "days": int(self._get_number_setting("retention_days")),
        }

    @api.model
    def _tell_reason(self, reason):
        """Why the AI does not answer, in the words of the assistant."""
        texts = {
            "quota": self.env._(
                "You've reached today's limit of open questions. Tomorrow you can ask "
                "me again; meanwhile, my guides and quick figures are still available."
            ),
            "limit": self.env._(
                "This month's budget for open questions has been used up. My guides "
                "and quick figures are still available."
            ),
        }
        return texts.get(reason, self.env._("For now I can help you with my guides."))

    @api.model
    def _tell_error(self, code):
        """What has gone wrong with the AI, for the administrator."""
        return {
            "library": self.env._(
                "The Python library «anthropic» is not installed on the server."
            ),
            "key": self.env._("The key is not valid, or it has no permission."),
            "credit": self.env._("The key's account has no credit left."),
            "model": self.env._("That model does not exist, or the key cannot use it."),
            "busy": self.env._("The provider is too busy right now. Try again later."),
            "connection": self.env._("The server cannot reach the AI provider."),
            "refusal": self.env._("The AI declined to answer that."),
            "too_long": self.env._("The answer was too long."),
        }.get(code) or self.env._("The AI could not answer (%s).", code)

    @api.model
    def _get_client(self, is_hard=False):
        """:param is_hard: a document to prepare or a long question: it never thinks
        less than usual, also when the administrator has asked for quick answers"""
        effort = self._get_setting("effort")
        effort = effort if effort in EFFORTS else EFFORT
        return lib.ai.AiClient(
            self._get_api_key(),
            self._get_model_name(),
            effort=EFFORT if is_hard and effort in ("low", "medium") else effort,
            max_tokens=MAX_TOKENS,
        )

    # ---------------------------------------------------------------- the question

    @api.model
    def _answer(self, question, conversation="", screen=None, follows=None):
        """Answer a question.

        :param dict screen: what the browser has read of the open screen: labels and
            help, without values
        :param follows: the ID of the answer that has opened a form for this same
            question: the AI goes on with it on the screen
        :return: a dict for the browser: ``status`` ("ok", "off", "quota"… or "error"),
            ``text``, ``act`` (what it has to do), ``cards``, ``next`` (what can be
            asked after it) and ``log_id``
        """
        self._check_enabled()
        question = str(question or "").strip()[:MAX_QUESTION]
        screen = screen if isinstance(screen, dict) else {}
        if not question:
            return {"status": "empty"}
        Log = self.env["phyllobit.ai.log"]
        opening = Log._get_opening(follows)
        if follows and not opening:
            return {"status": "error", "text": "", "log_id": False}
        log = {
            "question": question,
            "conversation": str(conversation or "")[:64],
            "screen": self._tell_place(screen)[:120],
        }
        reason = self._why_no_ai(is_test=bool(opening))
        if reason:
            log |= {"route": "none", "error": reason}
            log_id = Log._write_down(log).id
            text = self._tell_reason(reason) if reason in ("quota", "limit") else ""
            return {"status": reason, "text": text, "log_id": log_id}
        answer = lib.ai.loop.Answer()
        error = ""
        try:
            self._ask_ai(log, screen, answer, opening)
        except lib.ai.AiError as problem:
            error = problem.code
            _logger.warning("Assistant: no answer (%s): %s", error, problem.detail)
        log |= self._get_usage(answer) | {
            "route": "ai" if answer.calls else "none",
            "answer": answer.text,
            "error": error,
            "tools": ", ".join(dict.fromkeys(answer.tools)),
            "criterion": "\n".join(card["criterion"] for card in answer.cards),
            "guide_id": self._get_offered_guide(answer.act),
        }
        log_id = (opening._go_on(log) if opening else Log._write_down(log)).id
        result = {"status": "error" if error else "ok", "text": answer.text}
        if not error:
            result |= {
                "act": answer.act,
                "cards": answer.cards,
                "next": answer.following,
            }
        return result | {"log_id": log_id}

    @api.model
    def _ask_ai(self, log, screen, answer, opening):
        """The conversation with the AI; what comes out of it goes in ``answer``.

        :param dict log: the question, with its conversation
        :param opening: the question that has opened the form, when it goes on there
        """
        prompt = lib.ai.prompt
        question = log["question"]
        turns = opening._get_turns(log["conversation"])
        history = [(turn.question, turn.answer) for turn in turns]
        context = [
            prompt.now(self._tell_today(), self._tell_place(screen)),
            prompt.tagged("user", self._tell_user()),
            prompt.tagged("earlier", turns._tell_how()),
            prompt.tagged("screen", self._tell_screen(screen)),
            prompt.OPENED if opening else "",
        ]
        system, tools = self._get_prompt()
        known = [text for turn in history for text in turn]
        known += [question, *context, *(block["text"] for block in system)]

        def find_wrong(answer):
            """The figures that Odoo has not worked out."""
            text, _cards = lib.cards.chosen(answer.text, answer.cards)
            text, _following = lib.cards.offered(text)
            return lib.figures.invented(text, [*answer.said, *known], answer.said)

        def review(answer):
            """What is not right, for the AI to look at it again."""
            wrong = find_wrong(answer)
            return (
                prompt.WRONG_FIGURES.format(figures=", ".join(wrong)) if wrong else ""
            )

        lib.ai.loop.converse(
            self._get_client(bool(opening) or len(question) > LONG_QUESTION),
            system,
            tools,
            prompt.messages(history, question, *context),
            Toolbox(self, screen),
            answer,
            review,
        )
        self._finish(answer, find_wrong(answer))

    @api.model
    def _finish(self, answer, wrong):
        """The answer as the user gets it: without its marks nor wrong figures.

        :param wrong: the figures that the AI has not mended
        """
        is_filling = bool(answer.act) and answer.act.get("kind") == "fill"
        answer.text, answer.cards = lib.cards.chosen(
            answer.text, answer.cards, only_said=is_filling
        )
        answer.text, answer.following = lib.cards.offered(answer.text)
        if wrong:
            _logger.info(
                "Assistant: a figure of the AI was not of Odoo: %s", answer.text
            )
            if answer.cards and not answer.act:
                # What is right of the answer stays; the figures are on the card.
                answer.text = lib.figures.without(answer.text, wrong)
        # The card has the good figure, and the form what has been written. With neither
        # of them it is about something that is the same for everybody (a tax rate…):
        # the AI has already been asked to look at it again.
        if (wrong and answer.act) or not (answer.text or answer.cards):
            answer.text = self.env._("Here it is.")
        elif not answer.text:
            answer.text = self.env._("Here is what I found:")

    @api.model
    def _choose_tool(self, question):
        """What the AI would do first with a question, without doing it."""
        system, tools = self._get_prompt()
        now = lib.ai.prompt.now(self._tell_today(), "")
        messages = lib.ai.prompt.messages([], question, now)
        message, call = self._get_client().ask(system, tools, messages)
        answer = lib.ai.loop.Answer(calls=[call])
        self.env["phyllobit.ai.log"]._write_down(
            self._get_usage(answer)
            | {"question": question, "route": "ai", "tools": "test"}
        )
        for block in message.content:
            if block.type == "tool_use":
                return block.name, dict(block.input)
        return "text", {}

    # ------------------------------------------------------------ what it is told

    @api.model
    def _get_prompt(self):
        """The system prompt and the tools of this user."""
        with_data = self._is_on("data")
        datasets = []
        if with_data:
            everything = self.env["phyllobit.ai.data_model"]._get_all()
            datasets = [
                data.with_env(self.env)._get_definition() for data in everything
            ]
        prompt = lib.ai.prompt
        itself = prompt.about(
            **self._get_about(),
            quota=int(self._get_number_setting("daily_quota")),
            log=self._tell_menu("phyllobit_ai_assistant.menu_log"),
            overview=self._tell_menu("phyllobit_ai_assistant.menu_overview"),
        )
        Knowledge = self.env["phyllobit.ai.knowledge"]
        shared = prompt.shared(
            self._get_language(),
            Knowledge._get_index(),
            Knowledge._get_always(),
            itself,
            prompt.glossary(self._get_words()),
        )
        menus = self._get_user_menus().values()
        paths = [menu["path"].split(" › ") for menu in menus]
        own = prompt.catalogue(
            self.env["phyllobit.ai.guide"]._get_names(),
            datasets,
            prompt.menu_tree(paths),
        )
        tools = lib.ai.tools.definitions(with_data, self._is_on("fill"))
        return prompt.system(shared, own), tools

    @api.model
    def _get_words(self):
        """The buttons and the words that are on every screen of Odoo: the rest of what
        the AI knows of them is in English."""
        return {
            "New": self.env._("New"),
            "Save": self.env._("Save"),
            "Discard": self.env._("Discard"),
            "Archived": self.env._("Archived"),
            "Archive": self.env._("Archive"),
            "Duplicate": self.env._("Duplicate"),
            "Delete": self.env._("Delete"),
            "Print": self.env._("Print"),
            "Export": self.env._("Export"),
            "Import records": self.env._("Import records"),
            "Favourites": self.env._("Favourites"),
            "Save current search": self.env._("Save current search"),
            "Send message": self.env._("Send message"),
            "Log note": self.env._("Log note"),
            "Activity": self.env._("Activity"),
            "Confirm": self.env._("Confirm"),
            "Cancel": self.env._("Cancel"),
            "Reset to Draft": self.env._("Reset to Draft"),
            "Credit Note": self.env._("Credit Note"),
            "Pay": self.env._("Pay"),
            "Validate": self.env._("Validate"),
            "Return": self.env._("Return"),
            "Apply": self.env._("Apply"),
            "Draft": self.env._("Draft"),
            "Posted": self.env._("Posted"),
            "Settings › Users": self.env._("Settings › Users"),
        }

    @api.model
    def _tell_user(self):
        """Who asks: what «my» means, and who signs a text."""
        user = self.env.user
        lines = [f"Name: {user.name}"]
        # sudo: their own job and department, which not everybody can read.
        employee = user.sudo().employee_id if "employee_id" in user._fields else None
        if employee:
            lines += [
                f"{label}: {name}"
                for label, name in (
                    ("Job", employee.job_title or employee.job_id.name),
                    ("Department", employee.department_id.name),
                )
                if name
            ]
        if user.has_group("base.group_system"):
            lines.append("Is an administrator of Odoo")
        companies = ", ".join(self.env.companies.sudo().mapped("name"))
        return "\n".join([*lines, f"Works now in: {companies}"])

    @api.model
    def _tell_menu(self, xmlid):
        """Where a menu of the assistant is, also for who does not have it."""
        # sudo: only its name.
        menu = self.env.ref(xmlid).sudo()
        return menu.complete_name.replace("/", " › ")

    @api.model
    def _get_language(self):
        lang = self.env["res.lang"]._get_data(code=self.env.lang or "en_US")
        return lang.name or "English"

    @api.model
    def _tell_today(self):
        return f"{fields.Date.context_today(self):%A, %Y-%m-%d}"

    @api.model
    def _tell_place(self, screen):
        """Where the user is, without the name of the record that is open."""
        parts = [screen.get("app"), screen.get("action"), screen.get("view")]
        return " › ".join(str(part)[:60] for part in parts if part)

    @api.model
    def _get_offered_guide(self, act):
        if (act or {}).get("kind") != "guide":
            return False
        domain = [("code", "=", act["code"])]
        return self.env["phyllobit.ai.guide"].search(domain, limit=1).id

    @api.model
    def _get_usage(self, answer):
        """The tokens and the cost of all the requests of a question."""
        prices, problem = lib.ai.pricing.read_prices(self._get_setting("prices"))
        if problem:
            _logger.warning("Assistant: the price list is not right: %s", problem)
        calls = answer.calls
        return {
            "ai_model": calls[-1].model if calls else "",
            "requests": len(calls),
            "input_tokens": sum(call.input_tokens for call in calls),
            "output_tokens": sum(call.output_tokens for call in calls),
            "cache_write_tokens": sum(call.cache_write for call in calls),
            "cache_read_tokens": sum(call.cache_read for call in calls),
            "seconds": sum(call.seconds for call in calls),
            "cost": sum(
                lib.ai.pricing.cost(
                    prices,
                    call.model,
                    call.input_tokens,
                    call.output_tokens,
                    call.cache_write,
                    call.cache_read,
                )
                for call in calls
            ),
        }


class Toolbox:
    """The tools of a question: each one is a method ``_tool_<name>`` of the service."""

    def __init__(self, service, screen):
        self.service = service
        self.screen = screen

    def run(self, name, values):
        """:rtype: lib.ai.loop.Result"""
        if name not in lib.ai.tools.NAMES:
            return lib.ai.loop.Result(f"There is no tool '{name}'.", is_error=True)
        return self.service._run_tool(name, values, self.screen)
