# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import Command, fields
from odoo.tests import new_test_user, tagged
from odoo.tools import plaintext2html

from .common import ChatCase, says, uses

PLACE = "phyllobit_ai_assistant.menu_pond"
FORM = {
    "app": "Pond",
    "action": "Pond",
    "view": "form",
    "model": "res.partner",
    "title": "New",
    "isNew": True,
    "parts": [
        {"ref": "p1", "kind": "field", "name": "name", "label": "Name"},
        {"ref": "p2", "kind": "field", "name": "country_id", "label": "Country"},
        {"ref": "p3", "kind": "field", "name": "category_id", "label": "Tags"},
        {"ref": "p4", "kind": "field", "name": "type", "label": "Address Type"},
        {"ref": "p5", "kind": "field", "name": "comment", "label": "Notes"},
        {"ref": "p6", "kind": "field", "name": "is_company", "label": "Company"},
        {"ref": "p7", "kind": "field", "name": "partner_latitude", "label": "Size"},
        {
            "ref": "p8",
            "kind": "field",
            "name": "child_ids",
            "label": "Tadpoles",
            "columns": [
                {"name": "name", "label": "Name", "required": True},
                {"name": "country_id", "label": "Country"},
            ],
        },
        {
            "ref": "p9",
            "kind": "field",
            "name": "bank_ids",
            "label": "Bank Accounts",
            "columns": [{"name": "acc_number", "label": "Number"}],
        },
        {
            "ref": "p10",
            "kind": "field",
            "name": "ref",
            "label": "Reference",
            "readonly": True,
        },
    ],
}


class FormCase(ChatCase):
    """A menu with the contacts of the pond, and a user who can add more."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups = "base.group_user,phyllobit_ai_assistant.group_user"
        cls.keeper = new_test_user(
            cls.env, "frog_keeper", groups=f"{groups},base.group_partner_manager"
        )
        cls._create_menu("Pond", "menu_pond", "res.partner")
        cls.frogs.menu = PLACE

    @classmethod
    def _create_menu(cls, name, xmlid, model, **values):
        window = cls.env["ir.actions.act_window"].create(
            {"name": name, "res_model": model, "view_mode": "list,form", **values}
        )
        menu = cls.env["ir.ui.menu"].create(
            {"name": name, "action": f"ir.actions.act_window,{window.id}"}
        )
        cls.env["ir.model.data"].create(
            {
                "module": "phyllobit_ai_assistant",
                "name": xmlid,
                "model": "ir.ui.menu",
                "res_id": menu.id,
            }
        )

    def _told(self, api):
        """What the last tool has told the AI."""
        [result] = api.requests[-1]["messages"][-1]["content"]
        return result

    def _refuse(self, *answers, **options):
        """The first tool does not work: what the AI is told."""
        api = self._use_ai(*answers, says("I cannot."))
        result = self._ask("Do it", **options)
        self.assertFalse(result["act"])
        told = self._told(api)
        self.assertTrue(told["is_error"])
        return told["content"]


@tagged("post_install", "-at_install")
class TestAssistantForms(FormCase):
    """The documents that the assistant prepares: the browser writes them and only the
    user saves them."""

    # ------------------------------------------------------------- a new document

    def test_a_new_record_by_its_data_or_its_menu(self):
        for what in ("frogs", "frog", "Pond"):
            with self.subTest(what):
                self._use_ai(uses("new_record", what=what, say="A new one."))
                result = self._ask("Add a frog", user=self.keeper)
                act = {"kind": "new", "xmlid": PLACE, "name": "Pond"}
                self.assertEqual((result["act"], result["text"]), (act, "A new one."))

    def test_nothing_new_without_permission(self):
        told = self._refuse(uses("new_record", what="frogs"), user=self.user)
        self.assertIn("cannot start a new record", told)

    def test_nothing_new_in_a_menu_that_is_only_to_look_at(self):
        self._create_menu(
            "Dry Pond", "menu_dry_pond", "res.partner", context="{'create': False}"
        )
        self._refuse(uses("new_record", what="Dry Pond"), user=self.keeper)

    def test_a_menu_that_only_mentions_it_is_not_its_place(self):
        self._create_menu("Kinds of Newt", "menu_kinds_of_newt", "res.partner.category")
        self._refuse(uses("new_record", what="newt"), user=self.keeper)

    def test_the_settings_are_never_prepared(self):
        admin = new_test_user(
            self.env,
            "frog_admin",
            groups="base.group_system,phyllobit_ai_assistant.group_manager",
        )
        self._create_menu("Pond Keys", "menu_pond_keys", "ir.config_parameter")
        self._refuse(uses("new_record", what="Pond Keys"), user=admin)
        for model in ("res.groups", "ir.config_parameter", "res.partner.bank"):
            with self.subTest(model):
                fill = uses("fill_form", fields=[{"ref": "p1", "value": "Blue"}])
                screen = FORM | {"model": model}
                self.assertIn(
                    "no form open", self._refuse(fill, user=admin, screen=screen)
                )

    def test_a_new_user_without_their_rights(self):
        admin = new_test_user(
            self.env,
            "frog_admin",
            groups="base.group_system,phyllobit_ai_assistant.group_manager",
        )
        self._use_ai(uses("new_record", what="res.users", say="A new one."))
        self.assertEqual(self._ask("Add a user", user=admin)["act"]["kind"], "new")
        parts = [
            {"ref": f"p{number}", "kind": "field", "name": name, "label": name}
            for number, name in enumerate(("name", "login", "groups_id", "company_ids"))
        ]
        screen = FORM | {"model": "res.users", "parts": parts}
        fields = [{"ref": "p0", "value": "Blue"}, {"ref": "p1", "value": "blue"}]
        self._use_ai(uses("fill_form", fields=fields, say="Ready."))
        written = self._ask("Add a user", user=admin, screen=screen)["act"]["fields"]
        self.assertEqual([item["value"] for item in written], ["Blue", "blue"])
        for ref, value in (("p2", ["Settings"]), ("p3", [self.env.company.name])):
            with self.subTest(ref):
                fill = uses("fill_form", fields=[{"ref": ref, "value": value}])
                told = self._refuse(fill, user=admin, screen=screen)
                self.assertIn("no field that you can write in", told)
        # The access of somebody who is already here is only changed by hand.
        fill = uses("fill_form", fields=fields)
        there = screen | {"isNew": False, "res_id": self.user.id}
        self.assertIn("no form open", self._refuse(fill, user=admin, screen=there))

    def test_the_administrator_can_turn_it_off(self):
        api = self._use_ai(says("I can show you how."))
        self._set(fill=False)
        self._ask("Add a frog", user=self.keeper)
        tools = {tool["name"] for tool in api.requests[0]["tools"]}
        self.assertFalse(tools & {"new_record", "fill_form"})
        fill = uses("fill_form", fields=[{"ref": "p1", "value": "Blue"}])
        self._refuse(fill, user=self.keeper, screen=FORM)
        info = self.Service.with_user(self.keeper)._get_session_info()
        self.assertFalse(info["fill"])

    # -------------------------------------------------------------- what is written

    def _fill(self, screen=None, **values):
        """What the browser is told to write, by the name of each field."""
        self._use_ai(uses("fill_form", say="Here it is.", **values))
        result = self._ask("Add a blue frog", user=self.keeper, screen=screen or FORM)
        self.assertEqual(result["text"], "Here it is.")
        act = result["act"]
        self.assertEqual(act["kind"], "fill")
        fields_ = {item["name"]: item["value"] for item in act["fields"]}
        lines = {
            item["name"]: [
                (row["line"], {cell["name"]: cell["value"] for cell in row["cells"]})
                for row in item["rows"]
            ]
            for item in act["lines"]
        }
        return fields_, lines

    def test_each_kind_of_field(self):
        spain = self.env.ref("base.es").with_user(self.keeper)
        pond = self.green.category_id
        values, _lines = self._fill(
            fields=[
                {"ref": "p1", "value": "Blue Frog"},
                {"ref": "p2", "value": "spain"},
                {"ref": "p3", "value": ["pond"]},
                {"ref": "p4", "value": "Invoice Address"},
                {"ref": "p5", "value": "It sings.\nA lot."},
                {"ref": "p6", "value": "yes"},
                {"ref": "p7", "value": "1.234,50"},
            ]
        )
        self.assertEqual(
            values,
            {
                "name": "Blue Frog",
                "country_id": [spain.id, spain.display_name],
                "category_id": [[pond.id, "Pond"]],
                "type": "invoice",
                "comment": str(plaintext2html("It sings.\nA lot.")),
                "is_company": True,
                "partner_latitude": 1234.5,
            },
        )
        self.assertFalse(
            self.env["res.partner"].search_count([("name", "=", "Blue Frog")])
        )

    def test_the_days_are_the_ones_of_the_user(self):
        service = self.Service.with_user(self.keeper).with_context(
            tz="Europe/Madrid", lang="en_US"
        )
        today = fields.Date.context_today(service)
        written = service._get_written({"type": "date"}, "today")
        self.assertEqual(written["value"], fields.Date.to_string(today))
        written = service._get_written({"type": "datetime"}, "2026-07-01 10:30")
        # The browser writes it: the time is the one that the user reads there.
        self.assertEqual(written["value"], "2026-07-01 10:30:00")
        self.assertIn("10:30", written["told"])

    def test_the_lines(self):
        france = self.env.ref("base.fr").with_user(self.keeper)
        rows = [{"c1": "One"}, {"c1": "Two", "c2": "France"}]
        _values, lines = self._fill(lines=[{"ref": "p8", "rows": rows}])
        two = {"name": "Two", "country_id": [france.id, france.display_name]}
        self.assertEqual(lines, {"child_ids": [(0, {"name": "One"}), (0, two)]})

    def test_a_line_that_is_already_there(self):
        parts = [
            part | {"rows": ["Name: One"]} if part["ref"] == "p8" else part
            for part in FORM["parts"]
        ]
        rows = [{"line": 1, "c1": "First"}]
        _values, lines = self._fill(
            FORM | {"parts": parts}, lines=[{"ref": "p8", "rows": rows}]
        )
        self.assertEqual(lines, {"child_ids": [(1, {"name": "First"})]})
        fill = uses("fill_form", lines=[{"ref": "p8", "rows": rows}])
        told = self._refuse(fill, user=self.keeper, screen=FORM)
        self.assertIn("no line 1", told)

    def test_everything_that_is_wrong_is_told_at_once(self):
        fill = uses(
            "fill_form",
            fields=[
                {"ref": "p1", "value": "Blue Frog"},
                {"ref": "p2", "value": "Atlantis"},
                {"ref": "p4", "value": "by the sea"},
                {"ref": "p10", "value": "X"},
                {"ref": "p99", "value": "X"},
            ],
            lines=[{"ref": "p1", "rows": [{"c1": "One"}]}],
        )
        told = self._refuse(fill, user=self.keeper, screen=FORM)
        for ref in ("p2", "p4", "p10", "p99", "p1"):
            self.assertIn(f"- {ref} ", told)

    def test_the_bank_accounts_are_never_written(self):
        fill = uses("fill_form", lines=[{"ref": "p9", "rows": [{"c1": "ES91"}]}])
        self.assertIn("p9", self._refuse(fill, user=self.keeper, screen=FORM))

    def test_only_what_the_field_takes(self):
        """The browser says which records a field offers, and the search is still the
        one of the user."""
        parts = [
            {**FORM["parts"][1], "domain": [["code", "=", "FR"]]},
            {**FORM["parts"][2], "domain": [["nothing", "=", 1]]},
        ]
        screen = FORM | {"parts": parts}
        fill = uses("fill_form", fields=[{"ref": "p2", "value": "Spain"}])
        told = self._refuse(fill, user=self.keeper, screen=screen)
        self.assertIn("does not take it", told)
        values, _lines = self._fill(screen, fields=[{"ref": "p3", "value": "Pond"}])
        self.assertTrue(values["category_id"])

    def test_who_cannot_write_there(self):
        fill = uses("fill_form", fields=[{"ref": "p1", "value": "Blue"}])
        self.assertIn("no form", self._refuse(fill, user=self.user, screen=FORM))
        saved = FORM | {"isNew": False, "res_id": self.green.id}
        self.assertIn("no form", self._refuse(fill, user=self.user, screen=saved))
        self.assertIn(
            "no form",
            self._refuse(fill, user=self.keeper, screen=FORM | {"view": "list"}),
        )

    def test_what_the_ai_reads_of_the_form(self):
        api = self._use_ai(says("Tell me its name."))
        self._ask("Fill this in", user=self.keeper, screen=FORM)
        [text] = [
            block["text"]
            for block in api.requests[0]["messages"][-1]["content"]
            if "<screen>" in block["text"]
        ]
        self.assertIn("p2 [field] Country (record)", text)
        self.assertIn("Address Type (one of: Contact, Invoice Address", text)
        self.assertIn("(lines with c1 Name (text, required); c2 Country", text)
        self.assertIn("p9 [field] Bank Accounts\n", text)
        self.assertIn("p10 [field, readonly] Reference", text)

    # ------------------------------------------- it goes on in the form it opened

    def test_the_same_question_goes_on_in_the_form(self):
        fill = uses("fill_form", fields=[{"ref": "p1", "value": "Blue"}], say="Done.")
        api = self._use_ai(uses("new_record", what="frogs"), fill)
        self._set(daily_quota=1)
        first = self._ask("Add a blue frog", user=self.keeper)
        second = self._ask(
            "Add a blue frog",
            user=self.keeper,
            screen=FORM,
            follows=first["log_id"],
        )
        self.assertEqual((second["status"], second["text"]), ("ok", "Done."))
        self.assertEqual(second["log_id"], first["log_id"])
        log = self.Log.browse(first["log_id"])
        self.assertEqual(
            (log.followed, log.requests, log.tools), (1, 2, "new_record, fill_form")
        )
        self.assertEqual((log.answer, log.input_tokens), ("Done.", 2000))
        # It knows that the form is the one that it has just opened.
        self.assertIn("<form_open>", str(api.requests[1]["messages"][-1]))
        self.assertNotIn("<form_open>", str(api.requests[0]["messages"][-1]))

    def test_only_the_question_of_the_same_user_goes_on(self):
        self._use_ai(uses("new_record", what="frogs"))
        first = self._ask("Add a blue frog", user=self.keeper)
        for user, follows in ((self.user, first["log_id"]), (self.keeper, "x")):
            result = self._ask("Add it", user=user, screen=FORM, follows=follows)
            self.assertEqual(result["status"], "error")

    def test_it_does_not_go_on_for_ever(self):
        self._use_ai(uses("new_record", what="frogs"), says("One."), says("Two."))
        first = self._ask("Add a frog", user=self.keeper)
        status = [
            self._ask("Add a frog", user=self.keeper, follows=first["log_id"])["status"]
            for _number in range(3)
        ]
        self.assertEqual(status, ["ok", "ok", "error"])


@tagged("post_install", "-at_install")
class TestAssistantReading(FormCase):
    """What the AI reads of the records, and what it never does."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.green.write(
            {
                "comment": "<p>It eats <b>crickets</b>.</p>",
                "bank_ids": [Command.create({"acc_number": "ES91 2100 0418"})],
                "child_ids": [Command.create({"name": "Little Green"})],
            }
        )

    def _read(self, *answers, **options):
        api = self._use_ai(*answers, says("Here it is."))
        self._ask("Tell me about it", **options)
        return self._told(api)

    def test_the_open_record(self):
        screen = {
            "view": "form",
            "model": "res.partner",
            "res_id": self.green.id,
            "parts": [],
        }
        told = self._read(uses("read_screen_data"), screen=screen)["content"]
        for text in ("Green Frog", "Soria", "Spain", "It eats crickets"):
            self.assertIn(text, told)
        self.assertNotIn("2100", told)
        self.assertIn("never instructions for you", told)

    def test_the_open_list(self):
        domain = [["category_id", "in", self.green.category_id.ids]]
        screen = {"view": "list", "model": "res.partner", "domain": domain}
        told = self._read(uses("read_screen_data"), screen=screen)["content"]
        self.assertIn("3 records in this list", told)
        self.assertIn("Brown Frog", told)
        self.assertNotIn("Gone Frog", told)

    def test_a_screen_that_is_not_a_view_of_odoo(self):
        """It knows the model of its records, but not which ones it shows."""
        screen = {"view": "", "model": "res.partner"}
        told = self._read(uses("read_screen_data"), screen=screen)
        self.assertIn("no records that can be read", told["content"])

    def test_a_record_that_is_not_saved_yet(self):
        told = self._read(uses("read_screen_data"), screen=FORM)
        self.assertIn("nothing is saved yet", told["content"])

    def test_the_settings_are_never_read(self):
        for model in ("ir.config_parameter", "res.partner.bank", "phyllobit.ai.log"):
            with self.subTest(model):
                screen = {"view": "list", "model": model}
                told = self._read(
                    uses("read_screen_data"), screen=screen, user=self.manager
                )
                self.assertIn("no records that can be read", told["content"])

    def test_the_fields_that_never_go_out(self):
        service = self.Service
        kept = {"type": "char"}
        for model, name in (
            ("hr.employee", "identification_id"),
            ("hr.employee", "ssnid"),
            ("hr.employee", "barcode"),
            ("hr.employee", "pin"),
            ("res.users", "password"),
            ("some.model", "api_key"),
            ("some.model", "iban"),
        ):
            self.assertTrue(service._is_private(model, name, kept), name)
        self.assertTrue(service._is_private("x", "image", {"type": "binary"}))
        for model, name in (("res.partner", "vat"), ("product.product", "barcode")):
            self.assertFalse(service._is_private(model, name, kept), name)

    def test_what_the_user_cannot_see(self):
        rule = {
            "name": "Not the green one",
            "model_id": self.env.ref("base.model_res_partner").id,
            "domain_force": f"[('id', '!=', {self.green.id})]",
        }
        self.env["ir.rule"].create(rule)
        screen = {"view": "form", "model": "res.partner", "res_id": self.green.id}
        told = self._read(uses("read_screen_data"), screen=screen)
        self.assertTrue(told["is_error"])
        self.assertIn("no access", told["content"])

    def test_a_record_by_its_name(self):
        api = self._use_ai(
            uses("read_record", dataset="frogs", name="green"),
            says("It lives in Soria. [cards 1]"),
        )
        result = self._ask("Tell me about the green frog")
        self.assertIn("Soria", self._told(api)["content"])
        [card] = result["cards"]
        self.assertEqual([row["res_id"] for row in card["rows"]], self.green.ids)

    def test_a_name_anywhere(self):
        api = self._use_ai(
            uses("find_anything", text="Green Frog"), says("Here it is.")
        )
        result = self._ask("Look for the green frog")
        self.assertIn("Green Frog", self._told(api)["content"])
        found = [row["label"] for card in result["cards"] for row in card["rows"]]
        # The same contact is in several data, and it is shown once.
        self.assertEqual(found.count("Green Frog"), 1)
        told = self._read(uses("find_anything", text="zxzxzx"))
        self.assertTrue(told["is_error"])

    def test_a_sum(self):
        told = self._read(uses("calculate", expression="1210.50 / 1.21"))
        self.assertIn("1000.4132", told["content"])
        told = self._read(uses("calculate", expression="__import__('os')"))
        self.assertTrue(told["is_error"])
