# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

RATINGS = [("good", "Useful"), ("bad", "Not useful")]


class PhyllobitAiGuideRun(models.Model):
    """A guide that a user has followed, and how it ended.

    It says which guides help, which ones the users leave, and the step whose button
    the frog does not find any more.
    """

    _name = "phyllobit.ai.guide.run"
    _description = "Guide Followed with the Assistant"
    _order = "id desc"

    name = fields.Char(string="Guide", required=True, readonly=True)
    kind = fields.Selection(
        [
            ("guide", "Guide"),
            ("tour", "Screen tour"),
            ("menu", "Directions to a menu"),
            ("ai", "Made by the AI"),
        ],
        required=True,
        readonly=True,
        default="guide",
    )
    user_id = fields.Many2one(
        "res.users", required=True, readonly=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one("res.company", readonly=True, index=True)
    guide_id = fields.Many2one(
        "phyllobit.ai.guide",
        string="Guide Followed",
        readonly=True,
        index="btree_not_null",
        ondelete="set null",
    )
    mode = fields.Selection(
        [("teach", "Teach me"), ("take", "Take me there")], readonly=True
    )
    state = fields.Selection(
        [
            ("started", "Not finished"),
            ("finished", "Finished"),
            ("left", "Left halfway"),
        ],
        string="How It Ended",
        required=True,
        readonly=True,
        default="started",
    )
    last_step = fields.Char(readonly=True, help="The step where the user stopped.")
    lost_step = fields.Char(
        string="Step Not Found",
        readonly=True,
        help="The step whose element was not on the screen. If it is often the same "
        "one, that step needs checking.",
    )
    screen = fields.Char(readonly=True, help="The model and the view on the screen.")
    rating = fields.Selection(RATINGS, readonly=True)
    comment = fields.Char(string="What Was Missing", readonly=True)

    # --------------------------------------------------------------- the browser

    @api.model
    def _start_run(self, code="", name="", mode="teach", screen="", **kw):
        """Write down that the user starts a guide. It returns its ID."""
        # As the user: a guide of other groups is not found.
        guide = self.env["phyllobit.ai.guide"].search([("code", "=", code)], limit=1)
        kinds = {"menu": "menu", "shown": "ai"}
        kind = "guide" if guide else kinds.get(str(code).partition(":")[0], "tour")
        values = {
            "name": guide.name or str(name or code or "?")[:120],
            "kind": kind,
            "guide_id": guide.id,
            "mode": mode if mode in ("teach", "take") else "teach",
            "screen": str(screen or "")[:120],
            "user_id": self.env.uid,
            "company_id": self.env.company.id,
        }
        # sudo: the users do not write the usage, the assistant does it for them.
        return self.sudo().create(values).id

    @api.model
    def _get_own(self, run_id):
        """The run of the browser, if it is of this user."""
        domain = [("id", "=", int(run_id or 0)), ("user_id", "=", self.env.uid)]
        # sudo: the same as in _start_run.
        return self.sudo().search(domain, limit=1)

    @api.model
    def _end_run(self, run_id, state="left", step="", lost="", **kw):
        run = self._get_own(run_id)
        if run.state == "started":
            run.write(
                {
                    "state": "finished" if state == "finished" else "left",
                    "last_step": str(step or "")[:64],
                    "lost_step": str(lost or "")[:64],
                }
            )

    @api.model
    def _rate_run(self, run_id, rating="", comment="", **kw):
        run = self._get_own(run_id)
        if run and rating in dict(RATINGS):
            run.write({"rating": rating, "comment": str(comment or "")[:500]})

    # ------------------------------------------------------------------ cleaning

    @api.autovacuum
    def _gc_old_runs(self):
        """The usage is kept for the days of the settings (0: always)."""
        days = self.env["phyllobit.ai.service"]._get_number_setting("retention_days")
        if days > 0:
            limit = fields.Datetime.now() - relativedelta(days=days)
            self.search([("create_date", "<", limit)]).unlink()
