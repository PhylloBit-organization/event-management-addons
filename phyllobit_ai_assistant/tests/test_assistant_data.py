# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json

from psycopg2.errors import ReadOnlySqlTransaction

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger
from odoo.tools.misc import formatLang

from ..lib import data_query, names
from ..lib.data_query import QueryError, TooMuch
from ..models import ai_data_query
from .common import PondCase

MODULE = "phyllobit_ai_assistant"


@tagged("post_install", "-at_install")
class TestAssistantData(PondCase):
    """Odoo works out the figures, as the user and without writing."""

    def _pond(self, user=None, **context):
        return self.frogs.with_user(user or self.user).with_context(
            lang="en_US", **context
        )

    def _run(self, **values):
        return self._pond()._run(values)

    def _count(self, domain):
        return self.env["res.partner"].search_count(domain)

    def _number(self, value):
        env = self.env(context={"lang": "en_US"})
        return formatLang(env, value, digits=2)

    # ----------------------------------------------------------------- the figures

    def test_a_figure_is_the_one_of_its_list(self):
        card = self._run()
        self.assertEqual((card["kind"], card["title"]), ("figure", "Frogs"))
        self.assertEqual(card["figure"], "3")
        self.assertIn("Contacts of the pond", card["criterion"])
        self.assertEqual(card["action"]["res_model"], "res.partner")
        self.assertEqual(self._count(card["action"]["domain"]), 3)

    def test_a_figure_split_by_country(self):
        card = self._run(group_by="country_id")
        rows = [(row["label"], row["value"], row["share"]) for row in card["rows"]]
        self.assertEqual(rows, [("Spain", "2", 1.0), ("France", "1", 0.5)])
        self.assertEqual((card["figure"], card["more"]), ("3", False))
        for row in card["rows"]:
            self.assertEqual(str(self._count(row["domain"])), row["value"])
        self.assertEqual(card["action"]["context"]["group_by"], ["country_id"])

    def test_one_of_each_are_only_their_names(self):
        self.brown.country_id = self.env.ref("base.pt")
        card = self._run(group_by="country_id")
        self.assertEqual({row["value"] for row in card["rows"]}, {""})
        self.assertEqual((card["figure"], len(card["rows"])), ("3", 3))

    def test_the_rows_of_the_least(self):
        card = self._run(group_by="country_id", order="least", limit=1)
        self.assertEqual([row["label"] for row in card["rows"]], ["France"])
        self.assertTrue(card["more"])

    def test_an_amount_says_how_many_records_it_has(self):
        card = self._run(operation="sum", measure="partner_latitude")
        self.assertEqual(card["figure"], self._number(35.5))
        self.assertIn("Size", card["what"])
        self.assertIn("3 records", card["criterion"])
        average = self._run(operation="avg", measure="partner_latitude")
        self.assertEqual(average["figure"], self._number(35.5 / 3))

    def test_the_amounts_that_odoo_keeps_with_a_minus(self):
        card = self._run(operation="sum", measure="partner_longitude")
        self.assertEqual(card["figure"], self._number(30))
        highest = self._run(operation="max", measure="partner_longitude")
        self.assertEqual(highest["figure"], self._number(20))
        more = {"field": "partner_longitude", "operator": "more", "value": 15}
        self.assertEqual(self._run(filters=[more])["figure"], "1")
        ranking = self._pond()._run_top({"measure": "partner_longitude", "limit": 2})
        labels = [row["label"] for row in ranking["rows"]]
        self.assertEqual(labels, ["Brown Frog", "Green Frog"])

    def test_the_words_of_the_company(self):
        card = self._run(filters=[{"field": "big"}])
        self.assertEqual(card["figure"], "2")
        self.assertIn("Big", card["criterion"])
        small = self._run(filters=[{"field": "big", "value": False}])
        self.assertEqual(small["figure"], "1")

    # ----------------------------------------------------------------- the periods

    def _created_on(self, record, moment):
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s WHERE id = %s", (moment, record.id)
        )
        self.env.invalidate_all()

    def test_a_month_is_the_one_of_the_user(self):
        # In Madrid it is already the first of November.
        self._created_on(self.green, "2026-10-31 23:30:00")
        madrid, london = self._pond(tz="Europe/Madrid"), self._pond(tz="UTC")
        november = {"period": "2026-11"}
        self.assertEqual(madrid._run(november)["figure"], "1")
        self.assertEqual(london._run(november)["figure"], "0")
        self.assertIn("November 2026", madrid._run(november)["criterion"])
        months = madrid._run(november | {"group_by": "create_date:month"})
        [row] = months["rows"]
        self.assertEqual((row["label"], row["value"]), ("November 2026", "1"))
        self.assertEqual(self._count(row["domain"]), 1)

    def test_two_periods(self):
        self._created_on(self.green, "2026-11-10 12:00:00")
        self._created_on(self.brown, "2026-11-20 12:00:00")
        self._created_on(self.toad, "2026-10-20 12:00:00")
        card = self._run(period="2026-11", compare_with="previous")
        self.assertEqual((card["figure"], card["other"]), ("2", "1"))
        self.assertEqual((card["difference"], card["trend"]), ("+1", 1))
        self.assertIn("+100", card["change"])
        self.assertEqual((card["share"], card["other_share"]), (1.0, 0.5))
        self.assertEqual(self._count(card["action"]["domain"]), 2)

    def test_the_same_month_a_year_earlier(self):
        self._created_on(self.green, "2026-11-10 12:00:00")
        self._created_on(self.brown, "2026-10-20 12:00:00")
        self._created_on(self.toad, "2025-11-20 12:00:00")
        card = self._run(period="2026-11", compare_with="year_before")
        self.assertEqual((card["figure"], card["other"]), ("1", "1"))
        self.assertEqual(card["other_period"], "November 2025")

    def test_the_companies_are_the_ones_of_the_user(self):
        """The criterion says that they are companies: they can look like customers."""
        main = self.user.company_id
        self.assertNotIn("Compan", self._run()["criterion"])
        other = self.env["res.company"].create({"name": "Another Pond"})
        self.user.company_ids |= other
        one = self._pond(allowed_company_ids=main.ids)._run({})
        self.assertIn(f"Company: {main.name}", one["criterion"])
        both = self._pond(allowed_company_ids=(main | other).ids)._run({})
        self.assertIn(f"Companies: {main.name}, Another Pond", both["criterion"])

    # ------------------------------------------------------------------- the names

    def test_a_filter_by_the_name_that_is_said(self):
        for said in ("Spain", "spain", "Spaiin"):
            with self.subTest(said):
                card = self._run(filters=[{"field": "country_id", "value": said}])
                self.assertEqual(card["figure"], "2")
                self.assertIn("Spain", card["criterion"])

    def test_me_is_the_user_who_asks(self):
        self.green.user_id = self.user
        card = self._run(filters=[{"field": "user_id", "value": "me"}])
        self.assertEqual(card["figure"], "1")
        self.assertIn(self.user.name, card["criterion"])

    def test_a_name_that_is_not_there_or_is_of_several(self):
        with self.assertRaisesRegex(QueryError, "nothing called"):
            self._run(filters=[{"field": "country_id", "value": "Frogland"}])
        with self.assertRaisesRegex(QueryError, "nothing called"):
            self._pond()._find_named("Crocodile")
        found = self._pond()._find_named("Frog")
        self.assertFalse(names.only_one(found))
        self.assertEqual({key for key, *_rest in found}, {self.green.id, self.brown.id})
        toad = names.only_one(self._pond()._find_named("old toad"))
        self.assertEqual(toad[0], self.toad.id)

    def test_the_ones_that_can_be_are_shown_to_press_one(self):
        frogs = self._pond()
        card = frogs._get_options("Frog", frogs._find_named("Frog"))
        self.assertEqual((card["kind"], card["figure"]), ("records", "2"))
        ids = {row["res_id"] for row in card["rows"]}
        self.assertEqual(ids, {self.green.id, self.brown.id})
        self.assertEqual(self._count(card["action"]["domain"]), 2)

    def test_some_records_with_their_fields(self):
        card = self._pond()._run_find(
            {"text": "Brown Frog", "fields": ["city", "partner_longitude"]}
        )
        self.assertEqual((card["kind"], card["figure"]), ("records", "1"))
        [row] = card["rows"]
        self.assertEqual((row["label"], row["res_id"]), ("Brown Frog", self.brown.id))
        values = [item["value"] for item in row["values"]]
        self.assertEqual(values, ["Lugo", self._number(20)])

    # ------------------------------------------------------------- the permissions

    def test_nobody_gets_what_they_cannot_see(self):
        secrets = self.secrets.with_user(self.user)
        self.assertFalse(secrets._get_definition()["allowed"])
        with self.assertRaises(AccessError):
            secrets._run({})
        admin = self.env.ref("base.user_admin")
        self.assertTrue(self.secrets.with_user(admin)._get_definition()["allowed"])

    def test_the_rules_of_the_records_are_kept(self):
        # A contact of another company is not counted.
        other = self.env["res.company"].create({"name": "Another Pond"})
        self.toad.company_id = other
        self.assertEqual(self._run()["figure"], "2")

    def test_the_groups_of_some_data(self):
        self.frogs.group_ids = self.env.ref(f"{MODULE}.group_manager")
        self.assertFalse(self._pond()._is_allowed())
        self.assertTrue(self._pond(self.manager)._is_allowed())

    def test_a_field_that_the_user_cannot_read(self):
        city = self.env["res.partner"]._fields["city"]
        self.patch(city, "groups", "base.group_system")
        self.assertNotIn("city", self._pond()._get_definition()["fields"])
        with self.assertRaises(QueryError):
            self._run(filters=[{"field": "city", "value": "Soria"}])

    def test_the_database_does_not_write_while_it_reads(self):
        query = "UPDATE res_partner SET name = 'Prince' WHERE id = %s"
        with (
            mute_logger("odoo.sql_db"),
            self.assertRaises(ReadOnlySqlTransaction),
            self._pond()._read_only(),
        ):
            self.env.cr.execute(query, (self.green.id,))
        # And it writes again afterwards.
        self.green.name = "Prince"
        self.env.flush_all()
        self.assertEqual(self._run()["figure"], "3")

    def test_a_question_does_not_keep_the_database_busy(self):
        self.patch(ai_data_query, "MAX_MILLISECONDS", 50)
        with (
            mute_logger("odoo.sql_db"),
            self.assertRaises(TooMuch),
            self._pond()._read_only(),
        ):
            self.env.cr.execute("SELECT pg_sleep(2)")

    # ------------------------------------------------------------ the administrator

    def test_the_menu_of_some_data_can_have_moved(self):
        """«See in Odoo» opens the list of the first of its menus that has one."""
        window = self.env["ir.actions.act_window"].create(
            {"name": "The Pond", "res_model": "res.partner"}
        )
        screen = self.env["ir.actions.client"].create(
            {"name": "The Pond", "tag": "the_pond", "res_model": "res.partner"}
        )
        for name, action in (("menu_pond", window), ("menu_pond_screen", screen)):
            menu = self.env["ir.ui.menu"].create(
                {"name": "The Pond", "action": f"{action._name},{action.id}"}
            )
            self.env["ir.model.data"].create(
                {
                    "module": "base",
                    "name": name,
                    "model": menu._name,
                    "res_id": menu.id,
                }
            )
        self.frogs.menu = "base.menu_pond_before, base.menu_pond"
        self.assertEqual(self.frogs._get_window(), window)
        self.frogs.menu = "base.menu_pond_before"
        self.assertFalse(self.frogs._get_window())
        # The app opens in a screen of its own: a menu that nobody sees keeps the list.
        self.env.ref("base.menu_pond").active = False
        self.frogs.menu = "base.menu_pond_screen, base.menu_pond"
        self.assertEqual(self.frogs._get_window(), window)
        self.frogs.menu = "base.menu_pond_screen"
        self.assertFalse(self.frogs._get_window())

    def test_some_data_with_a_mistake_is_explained(self):
        for values in (
            {"domain": "[('no_such_field', '=', 1)]"},
            {"domain": "[('city', '='"},
            {"date_field": "no_such_field"},
            {"field_ids": [(0, 0, {"name": "no_such_field"})]},
            {"field_ids": [(0, 0, {"name": "comment", "can_measure": True})]},
            {"field_ids": [(0, 0, {"name": "x", "domain": "[('nothing', '=', 1)]"})]},
        ):
            with self.subTest(values), self.assertRaises(ValidationError):
                self.frogs.write(values)

    def test_the_data_of_the_modules_is_right(self):
        for data in self.Data._get_all():
            with self.subTest(data.code):
                self.assertEqual(data._get_problems(), [])

    def test_some_data_changed_by_hand_is_kept(self):
        contacts = self.env.ref(f"{MODULE}.data_contacts")
        original = contacts.criterion
        fields = contacts.field_ids.mapped("name")
        contacts.criterion = "Mine"
        contacts.field_ids[0].unlink()
        self.assertTrue(contacts.customized)
        self.Data._load_data_files(MODULE, ["sales"])
        self.assertEqual(contacts.criterion, "Mine")
        contacts.action_restore()
        self.assertFalse(contacts.customized)
        self.assertEqual(contacts.criterion, original)
        self.assertEqual(sorted(contacts.field_ids.mapped("name")), sorted(fields))


@tagged("post_install", "-at_install")
class TestAssistantLiveFigures(PondCase):
    """The figures that Odoo does not keep are worked out record by record."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.few = len(cls.user.groups_id)
        cls.many = len(cls.manager.groups_id)
        keepers = cls.user | cls.manager
        cls.keepers = cls.Data.create(
            {
                "code": "keepers",
                "name": "Keepers",
                "criterion": "Users of the pond",
                "model_name": "res.users",
                "domain": f"[('id', 'in', {keepers.ids})]",
                "field_ids": [
                    Command.create(
                        {"name": "groups_count", "label": "Keys", "can_measure": True}
                    ),
                    Command.create({"name": "company_id", "can_group": True}),
                    Command.create({"name": "login"}),
                ],
            }
        )

    def _keepers(self):
        return self.keepers.with_user(self.user).with_context(lang="en_US")

    def _run(self, **values):
        values = {"operation": "sum", "measure": "groups_count", **values}
        return self._keepers()._run(values)

    def test_it_can_be_added_up(self):
        field = self._keepers()._get_definition()["fields"]["groups_count"]
        self.assertTrue(field["live"])
        self.assertFalse(field["searchable"])
        self.assertGreater(self.many, self.few)
        self.assertEqual(self._run()["figure"], str(self.few + self.many))
        self.assertEqual(self._run(operation="max")["figure"], str(self.many))
        self.assertEqual(self._run(operation="min")["figure"], str(self.few))

    def test_it_can_be_split(self):
        card = self._run(group_by="company_id")
        [row] = card["rows"]
        self.assertEqual(row["label"], self.user.company_id.name)
        self.assertEqual(row["value"], str(self.few + self.many))
        each = self._run(group_by=data_query.EACH)
        values = [str(self.many), str(self.few)]
        self.assertEqual([row["value"] for row in each["rows"]], values)
        least = self._run(group_by=data_query.EACH, order="least", limit=1)
        self.assertEqual([row["res_id"] for row in least["rows"]], self.user.ids)
        self.assertTrue(least["more"])

    def test_it_can_be_a_filter(self):
        more = {"field": "groups_count", "operator": "more", "value": self.few}
        card = self._run(operation="count", filters=[more])
        self.assertEqual(card["figure"], "1")
        # The list of Odoo cannot look for it: it opens these ones.
        domain = card["action"]["domain"]
        self.assertEqual(self.env["res.users"].search(domain), self.manager)

    def test_it_puts_the_records_in_order(self):
        ranking = self._keepers()._run_top({"measure": "groups_count", "limit": 1})
        [row] = ranking["rows"]
        self.assertEqual(row["res_id"], self.manager.id)
        self.assertEqual(row["values"][0]["value"], str(self.many))
        self.assertTrue(ranking["more"])

    def test_not_with_too_many_records(self):
        self.patch(ai_data_query, "MAX_LIVE", 1)
        with self.assertRaises(TooMuch):
            self._run()
        # What Odoo keeps does not have that limit.
        self.assertEqual(self._run(operation="count", measure="")["figure"], "2")


@tagged("post_install", "-at_install")
class TestAssistantQueries(PondCase):
    """The questions with their answer already known."""

    def _create(self, **values):
        values = {"code": "how_many", "name": "How many frogs", **values}
        return self.Query.create({"data_model_id": self.frogs.id, **values})

    def _answer(self, code, user=None):
        query = self.Query.with_user(user or self.user)
        return query.with_context(lang="en_US")._answer(code)

    def _offered(self, user):
        return {query["code"] for query in self.Query.with_user(user)._get_catalog({})}

    def test_a_quick_question(self):
        filters = [{"field": "is_company", "operator": "is", "value": False}]
        self._create(filters=json.dumps(filters), keywords="how many frogs\nfrogs")
        self.assertIn("how_many", self._offered(self.user))
        card = self._answer("how_many")
        self.assertEqual((card["title"], card["figure"]), ("How many frogs", "2"))
        self.assertEqual(
            self.env["res.partner"].search_count(card["action"]["domain"]), 2
        )

    def test_a_quick_question_with_its_records(self):
        self._create(show="city, country_id", limit=2)
        card = self._answer("how_many")
        self.assertEqual((card["kind"], card["figure"]), ("records", "3"))
        self.assertEqual((len(card["rows"]), card["more"]), (2, True))
        labels = [value["label"] for value in card["rows"][0]["values"]]
        self.assertEqual(labels[0], "City")

    def test_the_records_without_more_fields(self):
        query = self._create(answer_type="list")
        card = self._answer("how_many")
        self.assertEqual((card["kind"], card["figure"]), ("records", "3"))
        self.assertEqual(card["rows"][0]["values"], [])
        # What it showed stays there, in case it is a list again.
        query.write({"show": "city", "answer_type": "figure"})
        self.assertEqual(self._answer("how_many")["kind"], "figure")

    def test_the_fields_to_show_make_a_list(self):
        query = self._create()
        self.assertEqual(query.answer_type, "figure")
        query.show = "city"
        self.assertEqual(query.answer_type, "list")

    # ---------------------------------------------------------- how many there are

    def _counts(self, user):
        return {row["code"]: row for row in self.Data.with_user(user)._get_counts()}

    def test_how_many_there_are(self):
        """Nobody has to write that question: any data can be counted."""
        offered = self._counts(self.user)["count:frogs"]
        self.assertEqual((offered["kind"], offered["words"]), ("query", "Frogs"))
        self.assertEqual(offered["name"], "Number of frogs")
        # Each one has its keeper: «how many do I have» are not all of them.
        self.assertTrue(offered["personal"])
        card = self._answer("count:frogs")
        self.assertEqual((card["title"], card["figure"]), ("Number of frogs", "3"))
        self.assertIn("Contacts of the pond", card["criterion"])

    def test_what_this_user_cannot_count(self):
        self.assertNotIn("count:secrets", self._counts(self.user))
        self.assertIn("count:secrets", self._counts(self.env.ref("base.user_admin")))
        for code in ("count:secrets", "count:no_such_data", "count:"):
            with self.subTest(code), self.assertRaises(AccessError):
                self._answer(code)

    def test_the_data_whose_number_says_nothing(self):
        self.frogs.can_count = False
        self.assertNotIn("count:frogs", self._counts(self.user))
        with self.assertRaises(AccessError):
            self._answer("count:frogs")

    def test_an_amount_does_not_say_how_many(self):
        query = self._create(operation="sum", measure="partner_latitude")
        size = {"type": "float"}
        definition = {"fields": {"partner_latitude": size}}
        self.assertFalse(query._is_money(definition))
        size["type"] = "monetary"
        self.assertTrue(query._is_money(definition))
        query.write({"operation": "count", "measure": False})
        self.assertFalse(query._is_money(definition))

    # ------------------------------------------------------------------- its form

    def test_the_form_offers_everything_by_its_name(self):
        query = self._create().with_user(self.manager).with_context(lang="en_US")
        choices = query.choices
        self.assertEqual(
            choices["measures"],
            [["partner_latitude", "Size"], ["partner_longitude", "Debt"]],
        )
        self.assertIn(["is_company", "Is a Company"], choices["groups"])
        self.assertEqual(choices["groups"][-1], [data_query.EACH, "Each record"])
        self.assertEqual(choices["by_date"], ["create_date"])
        self.assertIn(["next_30_days", "Next 30 days"], choices["periods"])
        self.assertIn("(the usual one)", choices["usual_date"])
        keeper = choices["fields"]["user_id"]
        self.assertEqual((keeper["relation"], keeper["is_person"]), ("res.users", True))
        country = choices["fields"]["country_id"]
        self.assertFalse(country["is_person"])
        self.assertIn(["is", "is"], country["operators"])
        created = dict(choices["fields"]["create_date"]["operators"])
        self.assertEqual(created["more"], "is after")
        size = dict(choices["fields"]["partner_latitude"]["operators"])
        self.assertEqual(size["more"], "is more than")

    def test_a_period_that_is_not_in_the_list_has_its_name(self):
        query = self._create(period="next_45_days").with_context(lang="en_US")
        self.assertIn(["next_45_days", "Next 45 days"], query.choices["periods"])
        # Dates are already words.
        query.period = "2026-11"
        self.assertNotIn("2026-11", dict(query.choices["periods"]))

    def test_what_the_administrator_cannot_read_is_not_offered(self):
        query = self._create(data_model_id=self.secrets.id)
        self.assertFalse(query.with_user(self.manager).choices)

    def test_a_question_made_in_its_form(self):
        with Form(self.Query.with_user(self.manager)) as form:
            form.name = "How big they are"
            form.data_model_id = self.frogs
            form.operation = "sum"
            form.measure = "partner_latitude"
            form.period = "this_month"
            form.compare_with = "previous"
            # Two periods or several rows, never the two things.
            form.group_by = "country_id"
            self.assertFalse(form.compare_with)
        query = form.record
        self.assertEqual(query.code, "how_big_they_are")
        self.assertEqual(self._answer(query.code)["kind"], "table")
        with Form(query) as form:
            form.data_model_id = self.secrets
            self.assertFalse(form.measure)
            self.assertFalse(form.group_by)
            form.operation = "count"

    def test_a_copy_has_its_own_name_and_code(self):
        query = self._create().with_context(lang="en_US")
        copies = query.copy() | query.copy()
        self.assertEqual(set(copies.mapped("name")), {"How many frogs (copy)"})
        codes = ["how_many_frogs_copy", "how_many_frogs_copy_2"]
        self.assertEqual(copies.mapped("code"), codes)
        both = self.Query.create(
            [{"name": "¿?", "data_model_id": self.frogs.id} for _number in range(2)]
        )
        self.assertEqual(both.mapped("code"), ["query", "query_2"])

    def test_trying_it_is_asking_the_frog(self):
        action = self._create().action_try()
        self.assertEqual(action["tag"], "phyllobit_ai_assistant.ask")
        self.assertEqual(action["params"]["code"], "how_many")

    def test_a_period_that_is_not_one_is_explained(self):
        for values in (
            {"period": "2026-13"},
            {"period": "2026", "compare_with": "the last one"},
        ):
            with (
                self.subTest(values),
                self.assertRaisesRegex(ValidationError, "is not a period"),
            ):
                self._create(**values)

    def test_a_question_that_is_not_for_this_user(self):
        self._create(data_model_id=self.secrets.id)
        self.assertNotIn("how_many", self._offered(self.user))
        with self.assertRaises(AccessError):
            self._answer("how_many")
        self.assertIn("how_many", self._offered(self.env.ref("base.user_admin")))

    def test_a_question_with_a_mistake_is_explained(self):
        for values in (
            {"filters": "{no"},
            {"filters": '[{"field": "no_such_field"}]'},
            {"group_by": "city"},
            {"operation": "sum", "measure": "city"},
            {"compare_with": "previous"},
            {"show": "no_such_field"},
        ):
            with self.subTest(values), self.assertRaises(ValidationError):
                self._create(**values)

    def test_a_period_in_words(self):
        """The administrator reads «Next 30 days», never ``next_30_days``."""
        query = self._create().with_context(lang="en_US")
        for period, label in (
            ("this_month", "This month"),
            ("next_30_days", "Next 30 days"),
            ("last_45_days", "Last 45 days"),
            ("last_12_months", "Last 12 months"),
            ("2026-11", "2026-11"),
            (False, ""),
        ):
            with self.subTest(period):
                query.period = period
                self.assertEqual(query.period_label or "", label)

    def test_the_quick_questions_of_the_modules(self):
        """Each figure is the one of the list that «See in Odoo» opens."""
        admin = self.env.ref("base.user_admin")
        env = self.env(context={"lang": "en_US"})
        codes = self._offered(admin)
        self.assertIn("contacts_month", codes)
        for code in sorted(codes):
            with self.subTest(code):
                card = self._answer(code, admin)
                self.assertTrue(card["criterion"])
                action = card["action"]
                Model = self.env[action["res_model"]].with_user(admin)
                count = Model.search_count(action["domain"])
                if card["kind"] == "records" or not card["what"]:
                    self.assertEqual(card["figure"], formatLang(env, count, 0))

    def test_a_question_changed_by_hand_is_kept(self):
        query = self.env.ref(f"{MODULE}.query_contacts_month")
        name = query.name
        query.name = "Mine"
        self.Data._load_data_files(MODULE, ["sales"])
        self.assertEqual(query.name, "Mine")
        query.action_restore()
        self.assertEqual((query.name, query.customized), (name, False))

    def test_what_the_browser_is_told_when_it_fails(self):
        self._create()
        service = self.Service.with_user(self.user)
        self.assertEqual(service._run_query("how_many")["figure"], "3")
        slow = TooMuch("There is too much data.")
        self.patch(type(self.Data), "_run", lambda *args, **kwargs: self._fail(slow))
        with self.assertRaisesRegex(UserError, "too much data"):
            service._run_query("how_many")
        self._set(enabled=False)
        with self.assertRaises(AccessError):
            service._run_query("how_many")

    def _fail(self, error):
        raise error
