# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools import mute_logger

from .. import lib
from .common import ChatCase, FakeApi, says, uses

CHAT_LOGGER = "odoo.addons.phyllobit_ai_assistant.models.ai_chat"
SCREEN = {
    "app": "Contacts",
    "action": "Contacts",
    "view": "form",
    "model": "res.partner",
    "title": "Contacts",
    "parts": [
        {"ref": "p1", "kind": "field", "label": "Name", "required": True},
        {"ref": "p2", "kind": "button", "label": "Save", "write": True},
    ],
}


@tagged("post_install", "-at_install")
class TestAssistantChat(ChatCase):
    """What a question becomes: a figure, a guide, a place or a few words."""

    def _read_by_the_ai(self, api):
        """What the last tool has told the AI."""
        [result] = api.requests[-1]["messages"][-1]["content"]
        return result

    # ----------------------------------------------------------------- the answers

    def test_a_figure_comes_from_odoo(self):
        api = self._use_ai(
            uses("count_records", dataset="frogs"), says("There are 3 frogs.")
        )
        result = self._ask("How many frogs are there?")
        self.assertEqual(
            (result["status"], result["text"]), ("ok", "There are 3 frogs.")
        )
        [card] = result["cards"]
        self.assertEqual((card["title"], card["figure"]), ("Frogs", "3"))
        told = self._read_by_the_ai(api)
        self.assertIn("3", told["content"])
        self.assertIn("Contacts of the pond", told["content"])
        self.assertNotIn("is_error", told)

    def test_the_question_is_written_down_with_its_cost(self):
        self._use_ai(uses("count_records", dataset="frogs"), says("There are 3."))
        result = self._ask("How many frogs are there?", screen=SCREEN)
        log = self.Log.browse(result["log_id"])
        self.assertEqual((log.user_id, log.route), (self.user, "ai"))
        self.assertEqual((log.tools, log.requests), ("count_records", 2))
        self.assertEqual((log.input_tokens, log.output_tokens), (2000, 200))
        self.assertAlmostEqual(log.cost, 0.0003, 5)
        self.assertEqual(log.criterion, result["cards"][0]["criterion"])
        self.assertEqual(log.screen, "Contacts › Contacts › form")

    def test_a_guide_ends_the_conversation(self):
        api = self._use_ai(
            uses("start_guide", code="welcome", mode="teach", say="Come with me.")
        )
        result = self._ask("How does this work?")
        guide = {"kind": "guide", "code": "welcome", "mode": "teach"}
        self.assertEqual((result["act"], result["text"]), (guide, "Come with me."))
        self.assertEqual(len(api.requests), 1)
        self.assertEqual(self.Log.browse(result["log_id"]).guide_id.code, "welcome")

    def test_a_guide_that_does_not_exist_is_not_started(self):
        api = self._use_ai(uses("start_guide", code="fly"), says("I cannot fly."))
        result = self._ask("Teach me to fly")
        self.assertFalse(result["act"])
        self.assertTrue(self._read_by_the_ai(api)["is_error"])

    def test_a_figure_that_is_not_of_odoo_is_looked_at_again(self):
        api = self._use_ai(
            says("There are 48,213 frogs."),
            uses("count_records", dataset="frogs"),
            says("There are 3 frogs."),
        )
        result = self._ask("How many frogs are there?")
        self.assertEqual(result["text"], "There are 3 frogs.")
        self.assertIn("48,213", str(api.requests[1]["messages"][-1]))

    def test_an_invented_figure_is_not_said_beside_the_good_one(self):
        self._use_ai(
            uses("count_records", dataset="frogs"),
            *[says("Here they are. There are 48,213 frogs.") for _number in range(3)],
        )
        result = self._ask("How many frogs are there?")
        self.assertEqual(result["text"], "Here they are.")
        self.assertEqual(result["cards"][0]["figure"], "3")

    def test_what_can_be_asked_next(self):
        self._use_ai(says("Hello. [next: How many frogs are there? | Add a frog]"))
        result = self._ask("Hello")
        self.assertEqual(result["text"], "Hello.")
        self.assertEqual(result["next"], ["How many frogs are there?", "Add a frog"])

    def test_a_wrong_question_is_mended(self):
        api = self._use_ai(
            uses("count_records", dataset="frogs", filters=[{"field": "colour"}]),
            uses("count_records", dataset="frogs"),
            says("There are 3."),
        )
        result = self._ask("How many green frogs?")
        problem = api.requests[1]["messages"][-1]["content"][0]
        self.assertTrue(problem["is_error"])
        self.assertIn("colour", problem["content"])
        self.assertEqual([card["figure"] for card in result["cards"]], ["3"])

    def test_a_menu_that_the_user_has(self):
        self._use_ai(uses("navigate", menu="Guides", say="Here they are."))
        result = self._ask("Where are the guides?", user=self.manager)
        menu = "phyllobit_ai_assistant.menu_guide"
        self.assertEqual(result["act"], {"kind": "menu", "xmlid": menu})

    def test_a_menu_that_the_user_does_not_have(self):
        api = self._use_ai(
            uses("navigate", menu="General Settings"), says("You have no access.")
        )
        self.assertFalse(self._ask("Open the settings")["act"])
        self.assertIn("no menu called", self._read_by_the_ai(api)["content"])

    def test_a_record_by_its_name(self):
        self._use_ai(uses("open_record", dataset="frogs", name="toad", say="Look."))
        action = self._ask("Open the toad")["act"]["action"]
        self.assertEqual(action["res_id"], self.toad.id)
        self.assertEqual(action["views"], [[False, "form"]])

    def test_a_record_that_can_be_several(self):
        """The user presses the good one, instead of writing its name again."""
        api = self._use_ai(
            uses("open_record", dataset="frogs", name="Frog"), says("Which one is it?")
        )
        result = self._ask("Open the frog")
        self.assertFalse(result["act"])
        [card] = result["cards"]
        ids = {row["res_id"] for row in card["rows"]}
        self.assertEqual(ids, {self.green.id, self.brown.id})
        self.assertIn("Ask the user", self._read_by_the_ai(api)["content"])

    def test_the_ai_says_which_cards_are_the_answer(self):
        self._use_ai(
            uses("count_records", dataset="frogs"),
            uses("count_records", dataset="frogs", filters=[{"field": "big"}]),
            says("There are 2 big ones. [cards 2]"),
        )
        result = self._ask("How many big frogs are there?")
        self.assertEqual(result["text"], "There are 2 big ones.")
        self.assertEqual([card["figure"] for card in result["cards"]], ["2"])

    def test_an_answer_that_is_only_its_card(self):
        self._use_ai(uses("count_records", dataset="frogs"), says("[cards 1]"))
        result = self._ask("How many frogs are there?")
        self.assertEqual(result["text"], "Here is what I found:")
        self.assertEqual(len(result["cards"]), 1)

    def test_a_list_with_its_filters(self):
        filters = [{"field": "country_id", "operator": "is", "value": "Spain"}]
        self._use_ai(
            uses("open_view", dataset="frogs", filters=filters, group_by="is_company")
        )
        action = self._ask("Show me the frogs of Spain")["act"]["action"]
        frogs = self.env["res.partner"].search(action["domain"])
        self.assertEqual(frogs, self.green | self.brown)
        self.assertEqual(action["context"]["group_by"], ["is_company"])

    def test_the_open_screen(self):
        steps = [
            {"ref": "p1", "text": "Type the name."},
            {"ref": "p9", "text": "This is not there."},
        ]
        api = self._use_ai(
            uses("get_screen_context"), uses("show_on_screen", steps=steps, say="Look.")
        )
        result = self._ask("How do I fill this in?", screen=SCREEN)
        self.assertIn("p1 [field, required] Name", self._read_by_the_ai(api)["content"])
        self.assertEqual(result["act"], {"kind": "steps", "steps": steps[:1]})

    def test_what_a_field_is_for(self):
        api = self._use_ai(
            uses("explain_field", field="Tax ID"), says("It is the tax number.")
        )
        self._ask("What is the tax ID?", screen=SCREEN)
        self.assertIn("Tax ID (char)", self._read_by_the_ai(api)["content"])

    # ------------------------------------------------------------- the permissions

    def test_what_the_user_cannot_see_is_not_answered(self):
        api = self._use_ai(
            uses("count_records", dataset="secrets"),
            says("You have no access to that."),
        )
        result = self._ask("How many parameters are there?")
        told = self._read_by_the_ai(api)
        self.assertTrue(told["is_error"])
        self.assertIn("no access", told["content"])
        self.assertEqual(result["cards"], [])

    def test_the_ai_only_knows_what_the_user_can_ask(self):
        api = self._use_ai(says("Hello."), says("Hello."))
        self._ask("Hello")
        known = "".join(block["text"] for block in api.requests[0]["system"])
        self.assertIn("secrets: Secrets — no access", known)
        self.assertIn("frogs: Frogs — Contacts of the pond", known)
        self.assertNotIn("a key of the tests", known)
        self._set(data=False)
        self._ask("Hello")
        self.assertNotIn("frogs: Frogs", str(api.requests[1]["system"]))
        tools = {tool["name"] for tool in api.requests[1]["tools"]}
        self.assertNotIn("count_records", tools)

    def test_the_frog_knows_about_itself(self):
        api = self._use_ai(says("I use Claude Haiku 5.5."))
        self._set(retention_days=90, daily_quota=25)
        self._ask("Which model do you run on, and for how long is this kept?")
        known = api.requests[0]["system"][1]["text"]
        for said in (
            "Claude Haiku 5.5",
            "for 90 days",
            "25 open questions",
            "Usage › Questions",
        ):
            self.assertIn(said, known)
        # The browser answers the short questions with the same.
        service = self.Service.with_user(self.user)
        about = {"model": "Claude Haiku 5.5", "days": 90}
        self.assertEqual(service._get_about(), about)
        self._set(ai=False)
        self.assertEqual(service._get_about()["model"], "")

    def test_the_conversation_is_of_its_user(self):
        api = self._use_ai(*[says("Hello.") for _number in range(3)])
        self._ask("The first one")
        self._ask("The second one")
        self._ask("Mine", user=self.other_user)
        texts = [json.dumps(request["messages"]) for request in api.requests]
        self.assertIn("The first one", texts[1])
        self.assertNotIn("The first one", texts[2])

    def test_it_knows_how_the_last_answers_were_worked_out(self):
        api = self._use_ai(
            uses("count_records", dataset="frogs"),
            says("There are 3."),
            says("Two of them."),
        )
        self._ask("How many frogs are there?")
        self._ask("And in Spain?")
        [text] = [
            block["text"]
            for block in api.requests[-1]["messages"][-1]["content"]
            if "<earlier>" in block["text"]
        ]
        self.assertIn("«How many frogs are there?»: count_records", text)
        self.assertIn("Contacts of the pond", text)

    def test_it_knows_who_asks(self):
        api = self._use_ai(says("Hello."))
        self._ask("Hello")
        asked = str(api.requests[0]["messages"][-1])
        self.assertIn(f"Name: {self.user.name}", asked)
        self.assertIn(self.env.company.name, asked)

    # ------------------------------------------------------- when it cannot answer

    def test_without_the_ai_the_guides_go_on(self):
        api = self._use_ai()
        self._set(ai=False)
        self.assertEqual(self._ask("Hello")["status"], "off")
        info = self.Service.with_user(self.user)._get_session_info()
        self.assertEqual((info["enabled"], info["ai"]), (True, False))
        self.assertIn("welcome", self._codes(self.user))
        self.assertEqual(api.requests, [])

    def test_without_a_key(self):
        params = self.env["ir.config_parameter"].sudo()
        for name in self.Service._get_key_parameters():
            params.set_param(name, False)
        result = self._ask("Hello")
        self.assertEqual((result["status"], result["text"]), ("no_key", ""))
        self.assertEqual(self.Log.browse(result["log_id"]).route, "none")

    def test_the_questions_of_a_day(self):
        self._use_ai(says("Hello."), says("Hello."))
        self._set(daily_quota=1)
        self.assertEqual(self._ask("One")["status"], "ok")
        result = self._ask("Two")
        self.assertEqual(result["status"], "quota")
        self.assertIn("Tomorrow", result["text"])
        self.assertEqual(self._ask("One", user=self.other_user)["status"], "ok")

    def test_the_administrator_measures_without_spending_the_quota(self):
        self._use_ai(says("Hello."))
        self._set(daily_quota=1)
        self.Log.sudo().create(
            {
                "question": "Two",
                "route": "ai",
                "tools": "test",
                "user_id": self.user.id,
            }
        )
        self.assertEqual(self._ask("One")["status"], "ok")

    def test_the_limit_of_a_month(self):
        self._use_ai(says("Hello."))
        self._set(monthly_limit=self.Log._get_month_cost() + 0.0001)
        self.assertEqual(self._ask("One")["status"], "ok")
        self.assertEqual(self._ask("Two", user=self.other_user)["status"], "limit")

    def test_the_provider_fails(self):
        self._use_ai(lib.ai.AiError("busy", "overloaded"), OSError("no network"))
        with mute_logger(CHAT_LOGGER):
            result = self._ask("Hello")
        self.assertEqual((result["status"], result["text"]), ("error", ""))
        log = self.Log.browse(result["log_id"])
        self.assertEqual((log.route, log.error), ("none", "busy"))
        with mute_logger(CHAT_LOGGER):
            self.assertEqual(self._ask("Hello")["status"], "error")

    def test_the_assistant_turned_off(self):
        self._set(enabled=False)
        with self.assertRaises(AccessError):
            self._ask("Hello")

    # ---------------------------------------------------- the accuracy questions

    def test_the_accuracy_questions(self):
        Question = self.env["phyllobit.ai.question"].with_user(self.manager)
        questions = Question.create(
            [
                {
                    "question": "How many frogs came this month?",
                    "tool": "count_records",
                    "expected": '{"dataset": "frogs", "period": "this_month"}',
                },
                {
                    "question": "And last month?",
                    "tool": "count_records",
                    "expected": '{"dataset": "frogs", "period": "last_month"}',
                },
            ]
        )
        asked = uses("count_records", dataset="frogs", period="this_month")
        self._use_ai(asked, asked)
        questions.action_run()
        self.assertEqual(questions.mapped("state"), ["right", "wrong"])
        self.assertEqual(questions[0].checked_model, "claude-haiku-5-5")

    def test_the_accuracy_questions_need_a_key(self):
        self._set(ai=False)
        question = self.env["phyllobit.ai.question"].create(
            {"question": "?", "tool": "count_records", "expected": "{}"}
        )
        with self.assertRaises(UserError):
            question.action_run()


@tagged("post_install", "-at_install")
class TestAssistantRoutes(HttpCase):
    """The routes that the browser asks, with the session of a user."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups = "base.group_user,phyllobit_ai_assistant.group_user"
        cls.user = new_test_user(cls.env, "frog_user", groups=groups)
        params = cls.env["ir.config_parameter"].sudo()
        for name, value in {
            "enabled": True,
            "ai": True,
            "data": True,
            "level": "basic",
            "model_basic": "claude-haiku-5-5",
            "api_key": "a key of the tests",
            "daily_quota": 0,
            "monthly_limit": 0,
        }.items():
            params.set_param(f"phyllobit_ai_assistant.{name}", value)

    def setUp(self):
        super().setUp()
        self.authenticate("frog_user", "frog_user")

    def test_the_catalogue(self):
        catalog = self.make_jsonrpc_request("/phyllobit_ai/catalog")
        self.assertIn("welcome", {guide["code"] for guide in catalog["guides"]})
        self.assertIn("contacts_month", {query["code"] for query in catalog["queries"]})
        self.assertIn("count:contacts", {count["code"] for count in catalog["counts"]})
        self.assertEqual(catalog["about"]["model"], "Claude Haiku 5.5")
        self.assertNotIn("a key of the tests", json.dumps(catalog))

    def test_a_quick_question(self):
        card = self.make_jsonrpc_request(
            "/phyllobit_ai/query",
            {"code": "contacts_month", "companies": self.user.company_id.ids},
        )
        self.assertEqual(card["action"]["res_model"], "res.partner")
        self.assertTrue(card["criterion"])
        everything = self.make_jsonrpc_request(
            "/phyllobit_ai/query",
            {"code": "count:contacts", "companies": self.user.company_id.ids},
        )
        self.assertEqual(everything["kind"], "figure")

    def test_the_companies_have_to_be_of_the_user(self):
        other = self.env["res.company"].create({"name": "Another Pond"})
        with mute_logger("odoo.http"), self.assertRaises(JsonRpcException):
            self.make_jsonrpc_request(
                "/phyllobit_ai/query",
                {"code": "contacts_month", "companies": other.ids},
            )

    def test_a_question_and_its_rating(self):
        api = FakeApi(says("Hello."))
        client = lib.ai.AiClient("a key", "claude-haiku-5-5", client=api)
        service = type(self.env["phyllobit.ai.service"])
        self.patch(service, "_get_client", lambda service, is_hard=False: client)
        result = self.make_jsonrpc_request("/phyllobit_ai/chat", {"question": "Hello"})
        self.assertEqual((result["status"], result["text"]), ("ok", "Hello."))
        self.make_jsonrpc_request(
            "/phyllobit_ai/log",
            {"event": "rate", "log_id": result["log_id"], "values": {"rating": "good"}},
        )
        log = self.env["phyllobit.ai.log"].browse(result["log_id"])
        self.assertEqual((log.user_id, log.rating), (self.user, "good"))
