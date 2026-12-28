# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from ..lib import guide_schema
from .common import AssistantCase

MODULE = "phyllobit_ai_assistant"


@tagged("post_install", "-at_install")
class TestAssistantGuides(AssistantCase):
    # ------------------------------------------------------------- the packages

    def test_the_guides_of_the_module_are_published(self):
        guide = self.env.ref(f"{MODULE}.guide_welcome")
        self.assertEqual((guide.state, guide.source), ("published", "module"))
        self.assertTrue(guide.step_ids)
        self.assertIn("welcome", self._codes(self.user))

    def test_a_guide_changed_by_hand_is_kept(self):
        guide = self.env.ref(f"{MODULE}.guide_search_list")
        steps = guide.step_ids.mapped("key")
        guide.step_ids[0].text = "Another text"
        self.assertTrue(guide.customized)
        self.Guide._load_guide_files(MODULE, ["general"])
        self.assertEqual(guide.step_ids[0].text, "Another text")
        guide.action_restore()
        self.assertFalse(guide.customized)
        self.assertNotEqual(guide.step_ids[0].text, "Another text")
        self.assertEqual(guide.step_ids.mapped("key"), steps)

    def test_an_update_brings_the_new_translations(self):
        self.env["res.lang"]._activate_lang("es_ES")
        guide = self.env.ref(f"{MODULE}.guide_search_list")
        in_spanish = guide.with_context(lang="es_ES")
        # What the version before said: loaded by the module, not written by hand.
        before = guide.with_context(install_mode=True)
        before.update_field_translations("name", {"es_ES": "Las palabras de antes"})
        self.assertEqual(in_spanish.name, "Las palabras de antes")
        self.assertFalse(guide.customized)
        self.Guide._load_guide_files(MODULE, ["general"])
        self.env["ir.module.module"]._load_module_terms([MODULE], ["es_ES"])
        self.assertEqual(in_spanish.name, "Buscar, filtrar y agrupar una lista")

    def test_a_translation_made_by_hand_is_kept(self):
        self.env["res.lang"]._activate_lang("es_ES")
        guide = self.env.ref(f"{MODULE}.guide_search_list")
        step = guide.step_ids[0]
        step.update_field_translations("text", {"es_ES": "A nuestra manera"})
        self.assertTrue(guide.customized)
        self.Guide._load_guide_files(MODULE, ["general"])
        in_spanish = step.with_context(lang="es_ES")
        self.assertEqual(in_spanish.text, "A nuestra manera")

    def test_archiving_a_guide_does_not_take_it_over(self):
        guide = self.env.ref(f"{MODULE}.guide_search_list")
        guide.active = False
        self.assertFalse(guide.customized)
        self.assertNotIn("search_list", self._codes(self.user))

    # ----------------------------------------------------------------- the JSON

    def test_paste_makes_a_draft_and_publish_shows_it(self):
        wizard = self.env["phyllobit.ai.guide.paste"].with_user(self.manager)
        wizard = wizard.create({"definition": json.dumps(self._guide_values())})
        wizard.action_paste()
        guide = self.Guide.search([("code", "=", "try_it")])
        self.assertEqual((guide.state, guide.source), ("draft", "manual"))
        self.assertNotIn("try_it", self._codes(self.user))
        guide.action_publish()
        self.assertIn("try_it", self._codes(self.user))
        copied = json.loads(guide.definition)
        self.assertEqual(copied["steps"][0]["target"], [".o_list_button_add"])

    def test_a_wrong_json_is_explained(self):
        Paste = self.env["phyllobit.ai.guide.paste"].with_context(lang="en_US")
        for text, problem in (
            ('{"name": "x",\n "steps" []}', "near line 2, character 10"),
            ("{}", "not a guide"),
            ("[1]", "not a guide"),
            ("3", "not a guide"),
        ):
            wizard = Paste.create({"definition": text})
            with self.subTest(text), self.assertRaisesRegex(UserError, problem):
                wizard.action_paste()

    def test_a_guide_that_saves_by_itself_cannot_be_published(self):
        values = self._guide_values()
        values["steps"][0] |= {"type": "auto", "target": ".o_form_button_save"}
        guide = self.Guide._load_records(
            [{"xml_id": f"{MODULE}.guide_wrong", "values": {"name": "x", "code": "x"}}]
        )
        with self.assertRaises(ValidationError):
            guide._set_definition(guide_schema.normalize(values) | {"code": "wrong"})
            guide.action_publish()

    def test_the_copy_has_its_own_code(self):
        guide = self.env.ref(f"{MODULE}.guide_welcome")
        copies = guide.copy() | guide.copy()
        first, second = copies.mapped("code")
        self.assertNotEqual(first, guide.code)
        self.assertEqual(second, f"{first}_2")
        self.assertEqual(set(copies.mapped("state")), {"draft"})
        self.assertEqual(len(copies[0].step_ids), len(guide.step_ids))

    # ------------------------------------------------------------- the recorder

    def _record(self, user=None, **values):
        """Save a guide that has been recorded: it has no code yet."""
        recorded = self._guide_values(code="", name="Create a contact", **values)
        guides = self.Guide.with_user(user or self.manager)
        return self.Guide.browse(guides.save_recording(recorded)["res_id"])

    def test_what_is_recorded_is_a_draft(self):
        guide = self._record()
        self.assertEqual((guide.state, guide.source), ("draft", "recorded"))
        self.assertEqual(guide.code, "create_a_contact")
        self.assertEqual(guide.step_ids.mapped("key"), ["new", "end"])
        self.assertNotIn(guide.code, self._codes(self.user))
        guide.with_user(self.manager).action_publish()
        self.assertIn(guide.code, self._codes(self.user))

    def test_two_recordings_with_the_same_name(self):
        guides = self._record() | self._record()
        self.assertEqual(
            guides.mapped("code"), ["create_a_contact", "create_a_contact_2"]
        )

    def test_a_recorded_button_works_in_any_database(self):
        """The button of an action has its number as a name: the guide keeps its XML ID,
        and the browser of each database receives its own number."""
        action = self.env.ref("base.action_partner_form")
        button = f"button[name='{action.id}']"
        step = {"id": "open", "text": "Press **Contacts**.", "target": button}
        guide = self._record(
            steps=[step, {"id": "end", "type": "end", "text": "Done!"}]
        )
        self.assertEqual(
            json.loads(guide.definition)["steps"][0]["target"],
            ["button[name='%(base.action_partner_form)d']"],
        )
        guide.action_publish()
        catalog = self.Service.with_user(self.user)._get_catalog()
        sent = next(one for one in catalog["guides"] if one["code"] == guide.code)
        self.assertEqual(sent["steps"][0]["target"], [button])

    def test_only_the_administrators_record(self):
        with self.assertRaises(AccessError):
            self._record(user=self.user)

    def test_the_button_that_records(self):
        guides = self.Guide.with_user(self.manager)
        self.assertEqual(guides.action_record()["tag"], f"{MODULE}.record")
        self._set(enabled=False)
        with self.assertRaises(AccessError):
            guides.action_record()

    # -------------------------------------------------------- who sees each guide

    def _publish(self, **values):
        guide = self.Guide.create({"name": "Try it", "code": "try_it"})
        guide._set_definition(guide_schema.normalize(self._guide_values(**values)))
        guide.action_publish()
        return guide

    def test_without_the_menu_there_is_no_guide(self):
        self._publish(start={"menu": "base.menu_administration"})
        self.assertNotIn("try_it", self._codes(self.user))
        self.assertIn("try_it", self._codes(self.env.ref("base.user_admin")))

    def test_the_first_menu_that_the_user_has(self):
        settings, guides = "base.menu_administration", f"{MODULE}.menu_guide"
        menus = [settings, "base.a_menu_that_does_not_exist", guides]
        go = {"id": "open", "type": "navigate", "menu": menus}
        end = {"id": "end", "type": "end", "text": "Done!"}
        guide = self._publish(start={"menu": menus}, steps=[go, end])
        self.assertEqual(guide.start_menu_id, self.env.ref(settings))
        self.assertNotIn("try_it", self._codes(self.user))
        admin = self.env.ref("base.user_admin")
        for user, menu in ((self.manager, guides), (admin, settings)):
            catalog = self.Service.with_user(user)._get_catalog()["guides"]
            entry = next(one for one in catalog if one["code"] == "try_it")
            self.assertEqual(entry["start"]["menu"], menu)
            self.assertEqual(entry["steps"][0]["menu"], menu)
        self.assertEqual(json.loads(guide.definition)["start"]["menu"], menus)

    def test_the_groups_of_a_guide(self):
        self._publish(groups=[f"{MODULE}.group_manager"])
        self.assertNotIn("try_it", self._codes(self.user))
        self.assertIn("try_it", self._codes(self.manager))

    def test_the_modules_of_a_guide(self):
        guide = self._publish(modules=["a_module_that_does_not_exist"])
        self.assertNotIn("try_it", self._codes(self.user))
        guide.required_modules = "web"
        self.assertIn("try_it", self._codes(self.user))
        guide.excluded_modules = "web"
        self.assertNotIn("try_it", self._codes(self.user))

    def test_only_the_administrators_write_guides(self):
        with self.assertRaises(AccessError):
            self.env.ref(f"{MODULE}.guide_welcome").with_user(self.user).name = "Mine"

    # -------------------------------------------------------------- on and off

    def test_the_assistant_can_be_turned_off(self):
        settings = self.env["res.config.settings"]
        settings.create({"phyllobit_ai_enabled": False}).execute()
        self.assertFalse(self.Service.with_user(self.user)._is_enabled())
        with self.assertRaises(AccessError):
            self.Service.with_user(self.user)._get_catalog()
