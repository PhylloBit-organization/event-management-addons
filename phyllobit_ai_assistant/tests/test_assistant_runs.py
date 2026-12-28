# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import tagged

from .common import AssistantCase


@tagged("post_install", "-at_install")
class TestAssistantRuns(AssistantCase):
    def _start(self, user, code="welcome", **values):
        service = self.Service.with_user(user)
        return service._track_run("start", None, {"code": code, **values})

    def test_a_run_from_its_start_to_its_rating(self):
        run_id = self._start(self.user, mode="take", screen="res.partner/list")
        run = self.Run.browse(run_id)
        self.assertEqual((run.user_id, run.state), (self.user, "started"))
        self.assertEqual(run.guide_id.code, "welcome")
        service = self.Service.with_user(self.user)
        service._track_run("end", run_id, {"state": "finished", "lost": "panel"})
        service._track_run("rate", run_id, {"rating": "bad", "comment": "Too short"})
        self.assertEqual(run.state, "finished")
        self.assertEqual((run.rating, run.comment), ("bad", "Too short"))
        guide = run.guide_id
        guide.invalidate_recordset()
        self.assertEqual((guide.run_count, guide.finished_rate), (1, 100))
        self.assertEqual((guide.bad_count, guide.lost_count), (1, 1))

    def test_tours_and_menus_are_not_guides(self):
        tour = self.Run.browse(self._start(self.user, "screen", name="Contacts"))
        self.assertEqual((tour.kind, tour.name), ("tour", "Contacts"))
        menu = self.Run.browse(self._start(self.user, "menu:base.menu_administration"))
        self.assertEqual(menu.kind, "menu")

    def test_nobody_touches_the_run_of_another_user(self):
        run_id = self._start(self.user)
        other = self.Service.with_user(self.other_user)
        other._track_run("end", run_id, {"state": "finished"})
        other._track_run("rate", run_id, {"rating": "bad"})
        run = self.Run.browse(run_id)
        self.assertEqual((run.state, run.rating), ("started", False))

    def test_each_user_reads_only_their_runs(self):
        mine, theirs = self._start(self.user), self._start(self.other_user)
        found = self.Run.with_user(self.user).search([])
        self.assertIn(mine, found.ids)
        self.assertNotIn(theirs, found.ids)
        self.assertLessEqual({mine, theirs}, set(self._runs_of_manager()))

    def _runs_of_manager(self):
        return self.Run.with_user(self.manager).search([]).ids

    def test_the_old_usage_is_deleted(self):
        old, recent = self._start(self.user), self._start(self.user)
        date = fields.Datetime.now() - relativedelta(days=400)
        self.env.cr.execute(
            "UPDATE phyllobit_ai_guide_run SET create_date = %s WHERE id = %s",
            (date, old),
        )
        self.env.invalidate_all()
        self.Run._gc_old_runs()
        self.assertFalse(self.Run.browse(old).exists())
        self.assertTrue(self.Run.browse(recent).exists())
