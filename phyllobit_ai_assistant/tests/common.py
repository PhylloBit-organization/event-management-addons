# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json
from types import SimpleNamespace

from odoo import Command
from odoo.tests import HttpCase, TransactionCase, new_test_user

from .. import lib

PLAY = """
(async () => {
    const { env } = odoo.__WOWL_DEBUG__.root;
    const result = await env.services.frog_guide_player.play(%s, %s);
    if (result.ok) {
        console.log("test successful");
    } else {
        console.error(`The guide did not end: ${JSON.stringify(result)}`);
    }
})();
"""


class AssistantCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Guide = cls.env["phyllobit.ai.guide"]
        cls.Run = cls.env["phyllobit.ai.guide.run"]
        cls.Service = cls.env["phyllobit.ai.service"]
        groups = "base.group_user,phyllobit_ai_assistant.group_user"
        cls.user = new_test_user(cls.env, "frog_user", groups=groups)
        cls.other_user = new_test_user(cls.env, "frog_other", groups=groups)
        cls.manager = new_test_user(
            cls.env,
            "frog_manager",
            groups=f"{groups},phyllobit_ai_assistant.group_manager",
        )
        cls._set(enabled=True, data=True, wide=True, fill=True)

    @classmethod
    def _guide_values(cls, code="try_it", **values):
        """The JSON of a guide with one button and its end."""
        return {
            "code": code,
            "name": "Try it",
            "keywords": ["try it"],
            "steps": [
                {"id": "new", "text": "Press **New**.", "target": ".o_list_button_add"},
                {"id": "end", "type": "end", "text": "Done!"},
            ],
            **values,
        }

    def _codes(self, user):
        catalog = self.Service.with_user(user)._get_catalog()
        return {guide["code"] for guide in catalog["guides"]}

    @classmethod
    def _set(cls, **values):
        """Change parameters of the assistant."""
        params = cls.env["ir.config_parameter"].sudo()
        for name, value in values.items():
            params.set_param(f"phyllobit_ai_assistant.{name}", value)


class PondCase(AssistantCase):
    """Three contacts of a pond, to count them, add them up and compare them, and some
    data that a normal user cannot read."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Data = cls.env["phyllobit.ai.data_model"]
        cls.Query = cls.env["phyllobit.ai.query"]
        tag = cls.env["res.partner.category"].create({"name": "Pond"})
        spain, france = cls.env.ref("base.es"), cls.env.ref("base.fr")
        cls.green, cls.brown, cls.toad, cls.gone = cls.env["res.partner"].create(
            [
                {
                    "name": name,
                    "category_id": [Command.link(tag.id)],
                    "country_id": country.id,
                    "city": city,
                    "is_company": is_company,
                    "partner_latitude": size,
                    # As Odoo keeps the amounts of the vendor bills.
                    "partner_longitude": -debt,
                    "active": active,
                }
                for name, country, city, is_company, size, debt, active in [
                    ("Green Frog", spain, "Soria", True, 10.5, 10, True),
                    ("Brown Frog", spain, "Lugo", False, 20, 20, True),
                    ("Old Toad", france, "Lyon", False, 5, 0, True),
                    ("Gone Frog", spain, "Soria", False, 100, 100, False),
                ]
            ]
        )
        cls.frogs = cls.Data.create(
            {
                "code": "frogs",
                "name": "Frogs",
                "criterion": "Contacts of the pond",
                "model_name": "res.partner",
                "domain": f"[('category_id', 'in', [{tag.id}])]",
                "date_field": "create_date",
                "field_ids": [
                    Command.create({"name": "country_id", "can_group": True}),
                    Command.create({"name": "user_id", "label": "Keeper"}),
                    Command.create({"name": "is_company", "can_group": True}),
                    Command.create({"name": "city", "label": "City"}),
                    Command.create({"name": "create_date", "can_group": True}),
                    Command.create(
                        {
                            "name": "partner_latitude",
                            "label": "Size",
                            "can_measure": True,
                        }
                    ),
                    Command.create(
                        {
                            "name": "partner_longitude",
                            "label": "Debt",
                            "can_measure": True,
                            "is_opposite": True,
                        }
                    ),
                    Command.create(
                        {
                            "name": "big",
                            "label": "big",
                            "domain": "[('partner_latitude', '>', 8)]",
                        }
                    ),
                ],
            }
        )
        cls.secrets = cls.Data.create(
            {
                "code": "secrets",
                "name": "Secrets",
                "criterion": "Parameters",
                "model_name": "ir.config_parameter",
                "field_ids": [Command.create({"name": "key"})],
            }
        )


def says(text):
    """An answer of the AI in words."""
    return _message("end_turn", SimpleNamespace(type="text", text=text))


def uses(tool, **values):
    """The AI asks for a tool."""
    return _message(
        "tool_use",
        SimpleNamespace(type="tool_use", id="call_1", name=tool, input=values),
    )


def _message(stop_reason, block):
    usage = SimpleNamespace(
        input_tokens=1000,
        output_tokens=100,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=0,
    )
    return SimpleNamespace(content=[block], stop_reason=stop_reason, usage=usage)


class FakeApi:
    """The provider of the AI: it answers what the test says and keeps the requests."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []
        self.messages = self.models = self

    def create(self, **params):  # pylint: disable=method-required-super
        self.requests.append({**params, "messages": list(params["messages"])})
        return self._next()

    def retrieve(self, model):
        self.requests.append(model)
        return self._next()

    def _next(self):
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class ChatCase(PondCase):
    """The chat with an AI that does what each test says: nothing goes out."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Log = cls.env["phyllobit.ai.log"]
        cls._set(
            ai=True,
            level="basic",
            model_basic="claude-haiku-5-5",
            prices=json.dumps(lib.ai.pricing.PRICES),
            api_key="a key of the tests",
            daily_quota=0,
            monthly_limit=0,
        )

    def _use_ai(self, *answers):
        api = FakeApi(*answers)
        client = lib.ai.AiClient("a key", "claude-haiku-5-5", client=api)
        self.patch(
            type(self.Service), "_get_client", lambda service, is_hard=False: client
        )
        return api

    def _ask(self, question, user=None, conversation="talk", screen=None, follows=None):
        service = self.Service.with_user(user or self.user).with_context(lang="en_US")
        return service._answer(question, conversation, screen, follows)


class GuideCase(HttpCase):
    """The browser does a guide by itself, as a user would, up to its last button."""

    def _play(self, code, url="/odoo", login="admin", **options):
        user = self.env["res.users"].search([("login", "=", login)])
        catalog = self.env["phyllobit.ai.service"].with_user(user)._get_catalog()
        if code not in {guide["code"] for guide in catalog["guides"]}:
            self.skipTest(f"{code} is not offered with the modules of this database")
        self.browser_js(
            url,
            PLAY % (json.dumps(code), json.dumps(options)),
            ready="odoo.isReady === true",
            login=login,
            timeout=120,
        )
