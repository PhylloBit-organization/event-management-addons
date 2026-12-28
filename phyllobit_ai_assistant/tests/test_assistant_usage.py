# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import base64
import io
import zipfile

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.modules.neutralize import get_neutralization_queries
from odoo.tests import tagged

from .. import lib
from ..models import ai_knowledge
from .common import ChatCase, FakeApi

MODULE = "phyllobit_ai_assistant"
MANUAL = """# How the pond works

## Feeding the frogs

The frogs eat twice a day: flies in the morning and crickets in the afternoon. The
keeper writes it down on the board of the pond.

## Cleaning the pond

The pond is cleaned on Mondays, before the visits, and the water is changed when the
month starts. The keeper of the pond is told beforehand.
"""


def _word(*paragraphs):
    """A Word document with these paragraphs: ``(style, text)``."""
    name = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    styles = "".join(
        f'<w:style w:styleId="S{level}"><w:name w:val="heading {level}"/></w:style>'
        for level in (1, 2)
    )
    body = "".join(
        f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>'
        f"<w:r><w:t>{text}</w:t></w:r></w:p>"
        for style, text in paragraphs
    )
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as package:
        package.writestr(
            "[Content_Types].xml",
            f'<Types><Override PartName="/word/document.xml" '
            f'ContentType="{kind}.document.main+xml"/><Override '
            f'PartName="/word/styles.xml" ContentType="{kind}.styles+xml"/></Types>',
        )
        package.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{name}"><w:body>{body}</w:body></w:document>',
        )
        package.writestr(
            "word/styles.xml", f'<w:styles xmlns:w="{name}">{styles}</w:styles>'
        )
    return content.getvalue()


@tagged("post_install", "-at_install")
class TestAssistantLog(ChatCase):
    """What is kept of each question, and who reads it."""

    def _write_down(self, user, **values):
        service = self.Service.with_user(user)
        values = {"question": "How do I find things?", "answer": "Look.", **values}
        return self.Log.browse(service._track_question("ask", None, values))

    def test_a_question_answered_in_the_browser(self):
        log = self._write_down(self.user, code="search_list", conversation="talk")
        self.assertEqual((log.user_id, log.route), (self.user, "local"))
        self.assertEqual((log.guide_id.code, log.cost), ("search_list", 0))
        unanswered = self._write_down(self.user, answer="")
        self.assertEqual(unanswered.route, "none")

    def test_only_its_user_rates_a_question(self):
        log = self._write_down(self.user)
        rating = {"rating": "bad", "comment": "It was another one"}
        self.Service.with_user(self.other_user)._track_question("rate", log.id, rating)
        self.assertFalse(log.rating)
        self.Service.with_user(self.user)._track_question("rate", log.id, rating)
        self.assertEqual((log.rating, log.comment), ("bad", "It was another one"))

    def test_each_user_reads_only_their_questions(self):
        mine, theirs = self._write_down(self.user), self._write_down(self.other_user)
        found = self.Log.with_user(self.user).search([])
        self.assertIn(mine.id, found.ids)
        self.assertNotIn(theirs.id, found.ids)
        everything = self.Log.with_user(self.manager).search([])
        self.assertLessEqual({mine.id, theirs.id}, set(everything.ids))
        with self.assertRaises(AccessError):
            mine.with_user(self.user).question = "Another one"
        with self.assertRaises(AccessError):
            mine.with_user(self.manager).cost = 0

    def test_the_frog_learns_a_question(self):
        log = self._write_down(
            self.user, question="where is my stuff", code="search_list"
        )
        log.with_user(self.manager).action_teach()
        guide = self.env.ref(f"{MODULE}.guide_search_list")
        self.assertIn("where is my stuff", guide.learned)
        # What it learns is not a change of the guide: the updates go on.
        self.assertFalse(guide.customized)
        catalog = self.Service.with_user(self.user)._get_catalog()
        [known] = [one for one in catalog["guides"] if one["code"] == "search_list"]
        self.assertIn("where is my stuff", known["keywords"])
        # Of several ones, only the ones that ended in a guide.
        with self.assertRaises(UserError):
            (self._write_down(self.user) + self._write_down(self.user)).action_teach()

    def test_the_old_questions_are_deleted(self):
        self._set(retention_days=30)
        old, recent = self._write_down(self.user), self._write_down(self.user)
        date = fields.Datetime.now() - relativedelta(days=31)
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE phyllobit_ai_log SET create_date = %s WHERE id = %s", (date, old.id)
        )
        self.env.invalidate_all()
        self.Log._gc_old_logs()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())


@tagged("post_install", "-at_install")
class TestAssistantKnowledge(ChatCase):
    """The manuals of the company."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Knowledge = cls.env["phyllobit.ai.knowledge"]
        # Not the manuals that other modules bring.
        cls.Knowledge.with_context(active_test=False).search([]).unlink()

    def _import(self, text=MANUAL, name="pond.md"):
        data = text if isinstance(text, bytes) else text.encode()
        file = self.env["ir.attachment"].create(
            {"name": name, "datas": base64.b64encode(data)}
        )
        wizard = self.env["phyllobit.ai.knowledge.import"].create(
            {"attachment_ids": [Command.link(file.id)]}
        )
        wizard.action_import()
        return self.Knowledge.search([("file_name", "=", name)])

    def test_a_manual_becomes_articles(self):
        articles = self._import()
        self.assertEqual(
            articles.mapped("name"), ["Feeding the frogs", "Cleaning the pond"]
        )
        self.assertEqual(set(articles.mapped("manual")), {"How the pond works"})
        found = self.Knowledge.with_user(self.user)._look_up("What do the frogs eat?")
        self.assertEqual(found[0]["name"], "Feeding the frogs")

    def test_a_word_with_or_without_its_accent(self):
        text = "Las certificaciónes del año se añaden aquí, una por una, cada mes. "
        article = self.Knowledge.create({"name": "Añadir", "body": text * 2})
        for question in ("como añado una certificación", "certificacion anadir"):
            found = self.Knowledge._look_up(question)
            self.assertIn(article.id, [item["id"] for item in found], question)

    def test_the_names_of_the_manuals_go_in_every_question(self):
        articles = self._import()
        index = self.Knowledge.with_user(self.user)._get_index()
        self.assertIn("How the pond works: Feeding the frogs · Cleaning", index)
        articles.group_ids = self.env.ref(f"{MODULE}.group_manager")
        self.assertNotIn("pond", self.Knowledge.with_user(self.user)._get_index())

    def test_a_manual_imported_again_keeps_what_was_chosen(self):
        feeding = self._import()[0]
        feeding.write({"keywords": "dinner", "is_always": True})
        articles = self._import(MANUAL.replace("Mondays", "Fridays"))
        self.assertEqual(len(articles), 2)
        self.assertEqual(
            (articles[0].keywords, articles[0].is_always), ("dinner", True)
        )
        self.assertIn("Fridays", articles[1].body)

    def test_an_article_only_for_some_users(self):
        articles = self._import()
        group = self.env.ref(f"{MODULE}.group_manager")
        articles.write({"group_ids": [Command.set(group.ids)], "is_always": True})
        question = "What do the frogs eat?"
        self.assertFalse(self.Knowledge.with_user(self.user)._look_up(question))
        self.assertTrue(self.Knowledge.with_user(self.manager)._look_up(question))
        self.assertNotIn("crickets", str(self._known(self.user)))
        self.assertIn("crickets", str(self._known(self.manager)))

    def _known(self, user):
        return self.Knowledge.with_user(user)._get_always()

    def test_a_manual_in_word(self):
        eating = "The frogs eat twice a day: flies in the morning and crickets later. "
        manual = _word(
            ("S1", "How the pond works"),
            ("S2", "Feeding the frogs"),
            ("", eating * 2),
            ("S2", "Cleaning the pond"),
            ("", "The pond is cleaned on Mondays, before the visits arrive. " * 2),
        )
        articles = self._import(manual, "pond.docx")
        self.assertEqual(
            articles.mapped("name"), ["Feeding the frogs", "Cleaning the pond"]
        )
        self.assertEqual(set(articles.mapped("manual")), {"How the pond works"})

    def test_only_files_that_can_be_read(self):
        for name in ("pond.pdf", "pond.doc", "pond.docx"):
            with self.subTest(name), self.assertRaisesRegex(UserError, name):
                self._import(name=name)

    # ---------------------------------------------------- the manuals of a module

    def _bring(self, text=MANUAL, needs=""):
        """Load a manual as the data file of a module does."""
        self.patch(ai_knowledge, "file_open", lambda *args, **kw: io.StringIO(text))
        self.Knowledge._load_manual_files(MODULE, {"pond": needs})
        return self.Knowledge.search([("package", "=", f"{MODULE}/pond")])

    def test_a_module_brings_its_manuals(self):
        articles = self._bring()
        self.assertEqual(
            articles.mapped("name"), ["Feeding the frogs", "Cleaning the pond"]
        )
        self.assertEqual(set(articles.mapped("manual")), {"How the pond works"})
        self.assertEqual(len(articles._get_package_data()), 2)
        # An update writes on the same ones, and keeps what was chosen by hand.
        articles[0].write({"keywords": "dinner", "is_always": True})
        updated = self._bring(MANUAL.replace("Mondays", "Fridays"))
        self.assertEqual(updated, articles)
        self.assertIn("Fridays", updated[1].body)
        self.assertEqual((updated[0].keywords, updated[0].is_always), ("dinner", True))
        self.assertFalse(any(updated.mapped("customized")))

    def test_an_article_changed_here_is_left_as_it_is(self):
        feeding = self._bring()[0]
        original = feeding.body
        feeding.body = "Our frogs only eat crickets."
        self.assertTrue(feeding.customized)
        self.assertTrue(feeding._get_package_data().noupdate)
        self._bring()
        self.assertEqual(feeding.body, "Our frogs only eat crickets.")
        feeding.action_restore()
        self.assertEqual(feeding.body, original)
        self.assertFalse(feeding.customized)
        self.assertFalse(feeding._get_package_data().noupdate)

    def test_an_article_that_its_module_no_longer_has(self):
        feeding = self._bring()[0]
        feeding.body = "Our frogs only eat crickets."
        self._bring(MANUAL.replace("Feeding the frogs", "The food"))
        with self.assertRaises(UserError):
            feeding.action_restore()

    def test_what_the_company_imports_goes_first(self):
        self._bring()
        own = MANUAL.replace("# How the pond works", "# How the pond works!")
        imported = self._import(own.replace("crickets", "worms"))
        self.assertFalse(self._bring())
        found = self.Knowledge._look_up("What do the frogs eat?")
        self.assertEqual([item["id"] for item in found], imported[0].ids)
        self.assertIn("worms", found[0]["body"])

    def test_the_manual_of_a_module_that_is_not_installed(self):
        self._bring(needs="a_module_that_nobody_has")
        reader = self.Knowledge.with_user(self.user)
        self.assertFalse(reader._look_up("What do the frogs eat?"))
        self.assertNotIn("pond", reader._get_index())
        self._bring(needs=MODULE)
        self.assertTrue(reader._look_up("What do the frogs eat?"))

    def test_the_manual_that_the_ai_chooses_goes_first(self):
        self._import()
        lake = MANUAL.replace("pond", "lake")
        self._import(lake, "lake.md")
        reader = self.Knowledge.with_user(self.user)
        for manual in (
            "How the pond works",
            "How the lake works",
            "how the LAKE works?",
        ):
            with self.subTest(manual):
                found = reader._look_up("What do the frogs eat?", manual)
                key = lib.articles.key
                self.assertEqual({key(one["manual"]) for one in found}, {key(manual)})
        # It is not there, or that manual does not exist: in all of them.
        self.Knowledge.create({"name": "Herons", "body": "The heron comes at dawn."})
        for manual in ("How the pond works", "Another one", ""):
            with self.subTest(manual):
                found = reader._look_up("When does the heron come?", manual)
                self.assertEqual([one["name"] for one in found], ["Herons"])


@tagged("post_install", "-at_install")
class TestAssistantSettings(ChatCase):
    def _settings(self, **values):
        return self.env["res.config.settings"].create(values)

    def test_the_saved_key_never_goes_back_to_the_browser(self):
        settings = self._settings(phyllobit_ai_api_key=" sk-new-1234 ")
        settings.execute()
        self.assertFalse(settings.phyllobit_ai_api_key)
        self.assertEqual(self.Service._get_api_key(), "sk-new-1234")
        shown = self._settings()
        self.assertFalse(shown.phyllobit_ai_api_key)
        self.assertEqual(shown.phyllobit_ai_saved_key, "••••1234")
        # Saving something else does not delete it.
        shown.execute()
        self.assertEqual(self.Service._get_api_key(), "sk-new-1234")
        shown.action_phyllobit_ai_remove_key()
        self.assertFalse(self._settings().phyllobit_ai_saved_key)
        with self.assertRaises(AccessError):
            shown.with_user(self.manager).action_phyllobit_ai_remove_key()

    def test_the_key_of_a_test_copy_is_deleted(self):
        self.env.flush_all()
        for query in get_neutralization_queries([MODULE]):
            self.env.cr.execute(query)
        self.env.invalidate_all()
        self.env.registry.clear_cache()
        params = self.env["ir.config_parameter"].sudo()
        self.assertFalse(params.get_param("phyllobit_ai_assistant.api_key"))

    def test_the_key_is_checked_without_spending(self):
        api = FakeApi("a model", lib.ai.AiError("key", "wrong"))
        self.patch(lib.ai.AiClient, "_get_client", lambda client: api)
        settings = self._settings()
        message = settings.action_phyllobit_ai_test()["params"]["message"]
        self.assertIn("claude-haiku-5-5", message)
        self.assertEqual(api.requests, ["claude-haiku-5-5"])
        with self.assertRaisesRegex(UserError, "key is not valid"):
            settings.action_phyllobit_ai_test()

    def test_the_values_that_are_not_right(self):
        for values in (
            {"phyllobit_ai_prices": "{no"},
            {"phyllobit_ai_prices": '{"a model": {"input": 1}}'},
            {"phyllobit_ai_threshold": 7},
        ):
            with self.subTest(values), self.assertRaises(ValidationError):
                self._settings(**values)

    def test_nothing_turned_off_comes_back(self):
        self._settings(phyllobit_ai_chat=False, phyllobit_ai_daily_quota=0).execute()
        settings = self._settings()
        self.assertFalse(settings.phyllobit_ai_chat)
        self.assertEqual(settings.phyllobit_ai_daily_quota, 0)
        self.assertEqual(self.Service.with_user(self.user)._why_no_ai(), "off")

    def test_only_for_some_users(self):
        self._settings(group_phyllobit_ai_everybody=False).execute()
        self.assertFalse(self.Service.with_user(self.user)._is_enabled())
        self.assertTrue(self.Service.with_user(self.manager)._is_enabled())
        group = self.env.ref(f"{MODULE}.group_user")
        self.user.groups_id = [Command.link(group.id)]
        self.assertTrue(self.Service.with_user(self.user)._is_enabled())
