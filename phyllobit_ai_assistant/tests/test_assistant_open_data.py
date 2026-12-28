# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo.tests import tagged

from .common import ChatCase, says, uses


@tagged("post_install", "-at_install")
class TestAssistantOpenData(ChatCase):
    """What nobody has prepared: any record that the user can open, and nothing else."""

    def _run(self, *answers, **options):
        """What the last tool has told the AI, and the answer."""
        api = self._use_ai(*answers, says("Here it is."))
        result = self._ask("Tell me", **options)
        [told] = api.requests[-1]["messages"][-1]["content"]
        return told["content"], bool(told.get("is_error")), result

    def test_by_its_name_or_its_model(self):
        for what in ("res.country", "all:res.country", "Country"):
            with self.subTest(what):
                told, is_error, _result = self._run(uses("look_into", what=what))
                self.assertFalse(is_error)
                self.assertIn("all:res.country", told)

    def test_the_same_tools_work_with_it(self):
        told, is_error, result = self._run(
            uses(
                "search_records",
                dataset="all:res.country",
                filters=[{"field": "code", "value": "ES"}],
                fields=["phone_code"],
            )
        )
        self.assertFalse(is_error)
        self.assertIn("34", told)
        self.assertEqual(len(result["cards"][0]["rows"]), 1)

    def test_the_other_fields_of_what_is_prepared(self):
        self.green.ref = "FROG-7"
        search = uses("search_records", dataset="frogs", text="Green", fields=["ref"])
        told, is_error, _result = self._run(search)
        self.assertFalse(is_error)
        self.assertIn("FROG-7", told)
        # They are not in the catalogue: the AI looks for them when it needs them.
        self.assertNotIn("ref", self.frogs._get_definition()["fields"])

    def test_what_is_never_read(self):
        for model in (
            "ir.config_parameter",
            "res.partner.bank",
            "mail.message",
            "phyllobit.ai.log",
            "res.config.settings",
            "nothing.at.all",
        ):
            with self.subTest(model):
                count = uses("count_records", dataset=f"all:{model}")
                self.assertTrue(self._run(count, user=self.manager)[1])

    def test_the_private_fields_stay_out(self):
        told, _is_error, _result = self._run(uses("look_into", what="res.users"))
        self.assertNotIn("password", told)

    def test_the_permissions_are_the_ones_of_the_user(self):
        count = uses("count_records", dataset="all:res.partner.category")
        self.assertFalse(self._run(count)[1])
        self.env["ir.model.access"].search(
            [("model_id.model", "=", "res.partner.category")]
        ).perm_read = False
        self.assertTrue(self._run(count)[1])

    def test_what_is_kept_for_a_group(self):
        """The administrator has said who can ask about something: it is not asked by
        another way."""
        self.frogs.group_ids = self.env.ref("phyllobit_ai_assistant.group_manager")
        count = uses("count_records", dataset="all:res.partner")
        self.assertTrue(self._run(count)[1])
        self.assertFalse(self._run(count, user=self.manager)[1])

    def test_what_is_archived_is_not_asked_by_another_way(self):
        self.frogs.active = False
        count = uses("count_records", dataset="all:res.partner")
        self.assertTrue(self._run(count, user=self.manager)[1])

    def test_the_administrator_can_turn_it_off(self):
        self._set(wide=False)
        count = uses("count_records", dataset="all:res.country")
        self.assertTrue(self._run(count)[1])
        search = uses("search_records", dataset="frogs", fields=["ref"])
        self.assertTrue(self._run(search)[1])
