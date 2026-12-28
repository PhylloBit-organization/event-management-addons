# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from datetime import datetime, time, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged
from odoo.tools import SQL

from .common import AssistantCase

TZ = "Europe/Madrid"
SHOWN = """
(async () => {
    const find = (selector) => document.querySelector(`.o_pai_over ${selector}`);
    for (let tries = 0; tries < 60 && !find("h2"); tries++) {
        await new Promise((resolve) => setTimeout(resolve, 250));
    }
    if (find(".o_pai_over_new") || find("[data-part='runs'] .o_pai_days")) {
        console.log("test successful");
    } else {
        console.error("The overview is not drawn");
    }
})();
"""


@tagged("post_install", "-at_install")
class TestAssistantOverview(AssistantCase):
    """The first screen of the administrators, with the use of a new company."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pond = cls.env["res.company"].create({"name": "The Pond"})
        cls.manager.write(
            {"company_ids": [Command.set(cls.pond.ids)], "company_id": cls.pond.id}
        )
        cls.guide = cls.Guide._create_draft(cls._guide_values("pond_new"))
        cls.guide.action_publish()

    def _read(self, days=30):
        Overview = self.env["phyllobit.ai.overview"].with_user(self.manager)
        return Overview.with_context(
            tz=TZ, lang="en_US", allowed_company_ids=self.pond.ids
        ).get_overview(days)

    def _add(self, model, days=0, user=None, **values):
        """Something that a user did some days ago."""
        record = self.env[model].create(
            {
                "user_id": (user or self.user).id,
                "company_id": self.pond.id,
                **values,
            }
        )
        record.flush_recordset()
        today = fields.Date.context_today(record.with_context(tz=TZ))
        # At noon, to be the same day everywhere.
        moment = datetime.combine(today, time(12)) - timedelta(days=days)
        table = SQL.identifier(record._table)
        self.env.cr.execute(
            SQL(
                "UPDATE %s SET create_date = %s WHERE id = %s", table, moment, record.id
            )
        )
        record.invalidate_recordset(["create_date"])
        return record

    def _add_run(self, days=0, **values):
        values = {"name": "Try it", "guide_id": self.guide.id, **values}
        return self._add("phyllobit.ai.guide.run", days, **values)

    def _add_question(self, question, days=0, **values):
        values = {"question": question, "route": "none", **values}
        return self._add("phyllobit.ai.log", days, **values)

    def test_only_the_administrators_see_it(self):
        Overview = self.env["phyllobit.ai.overview"]
        with self.assertRaises(AccessError):
            Overview.with_user(self.user).get_overview()

    def test_nobody_has_used_it(self):
        shown = self._read()
        self.assertTrue(shown["is_new"])
        self.assertEqual((shown["people"], shown["guides"]), (0, []))
        self._add_run(days=300)
        shown = self._read()
        # It was used, but not in these days.
        self.assertFalse(shown["is_new"])
        self.assertEqual(shown["runs"], {"now": {}, "before": {}})

    def test_the_figures_of_a_period(self):
        self._add_run(state="finished", rating="good")
        self._add_run(days=2, state="left", user=self.other_user)
        self._add_run(days=40, state="finished")
        self._add_question("Where is it?", days=2, route="local", rating="bad")
        shown = self._read()
        self.assertEqual(shown["runs"]["now"], {"finished": 1, "left": 1})
        self.assertEqual(shown["runs"]["before"], {"finished": 1})
        self.assertEqual(shown["questions"]["now"], {"local": 1})
        self.assertEqual(shown["people"], 2)
        self.assertEqual(shown["ratings"], {"good": 1, "bad": 1})
        self.assertEqual(len(shown["columns"]), 30)
        self.assertEqual([one["runs"] for one in shown["columns"][-3:]], [1, 0, 1])
        self.assertEqual(shown["columns"][-3]["questions"], 1)
        [guide] = shown["guides"]
        self.assertEqual((guide["id"], guide["times"]), (self.guide.id, 2))
        # The records of a figure are the ones that its list opens.
        Run = self.Run.with_user(self.manager).with_company(self.pond)
        self.assertEqual(Run.search_count(shown["domain"]), 2)
        self.assertEqual(Run.search_count(shown["columns"][-1]["domain"]), 1)
        self.assertEqual(self._read(7)["runs"]["before"], {})
        self.assertEqual(len(self._read(84)["columns"]), 12)
        # Any other number of days is the usual period.
        self.assertEqual(self._read(12345)["days"], 30)

    def test_the_steps_where_the_users_get_stuck(self):
        self._add_run(state="left", last_step="new", lost_step="new")
        for _time in range(2):
            self._add_run(state="left", last_step="a_step_of_before")
        self._add_run(state="left", last_step="end")
        rows = [
            (row["step"], row["times"], row["is_lost"]) for row in self._read()["stuck"]
        ]
        self.assertEqual(
            rows, [("a_step_of_before", 2, False), ("Press New.", 1, True)]
        )

    def test_a_question_is_taught(self):
        self._add_question("¿Where is my STUFF?")
        log = self._add_question("where is my stuff", days=1)
        [asked] = self._read()["unanswered"]
        self.assertEqual((asked["text"], asked["times"]), ("¿Where is my STUFF?", 2))
        # From its record: the administrator says which guide it is.
        action = log.with_user(self.manager).action_teach()
        self.assertEqual(action["res_model"], "phyllobit.ai.teach")
        Teach = self.env["phyllobit.ai.teach"].with_user(self.manager)
        teach = Teach.with_context(**action["context"]).create({})
        self.assertEqual(teach.question, "where is my stuff")
        with self.assertRaises(UserError):
            teach.action_teach()
        teach.guide_id = self.guide
        teach.action_teach()
        self.assertIn("where is my stuff", self.guide.learned)
        self.assertEqual(self._read()["unanswered"], [])

    def test_what_the_users_have_missed(self):
        self._add_run(days=1, rating="bad", comment="It does not say the date")
        log = self._add_question("How many?", route="ai", rating="bad")
        self._add_run(rating="good")
        comments = self._read()["comments"]
        self.assertEqual(
            [(one["title"], one["comment"]) for one in comments],
            [("How many?", ""), ("Try it", "It does not say the date")],
        )
        self.assertEqual(comments[0]["log_id"], log.id)
        self.assertEqual(comments[1]["guide_id"], self.guide.id)

    def test_the_ai_fails_until_it_answers(self):
        self._add_question("How many?", error="credit")
        shown = self._read()
        self.assertEqual(shown["failure"]["times"], 1)
        self.assertIn("credit", shown["failure"]["text"])
        # It is not a question that the frog does not know.
        self.assertEqual(shown["unanswered"], [])
        self._add_question("How many now?", route="ai")
        self.assertFalse(self._read()["failure"])


@tagged("post_install", "-at_install")
class TestAssistantOverviewScreen(HttpCase):
    def test_the_overview_opens(self):
        self.browser_js(
            "/odoo/assistant", SHOWN, ready="odoo.isReady === true", login="admin"
        )
