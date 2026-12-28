# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .ai_guide_run import RATINGS

ROUTES = [
    ("local", "Without the AI"),
    ("ai", "AI"),
    ("none", "No answer"),
]
# How many turns of a conversation the AI remembers, and for how long.
MAX_TURNS = 10
MAX_MINUTES = 60
# Of the last ones it also knows how they were worked out.
MAX_WORKED_OUT = 3
# A question can open a form and go on there: how many times, and until when.
MAX_FOLLOWED = 2
MAX_OPEN_MINUTES = 10
# What is added up when a question goes on.
USED = (
    "requests",
    "input_tokens",
    "output_tokens",
    "cache_write_tokens",
    "cache_read_tokens",
    "cost",
    "seconds",
)


class PhyllobitAiLog(models.Model):
    """A question of a user: how it was answered and what it cost.

    It is the only thing that the assistant writes, together with the guides followed.
    """

    _name = "phyllobit.ai.log"
    _description = "Question to the Assistant"
    _order = "id desc"
    _rec_name = "question"

    user_id = fields.Many2one(
        "res.users", required=True, readonly=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one("res.company", readonly=True, index=True)
    conversation = fields.Char(readonly=True, index=True)
    question = fields.Text(required=True, readonly=True)
    answer = fields.Text(readonly=True)
    route = fields.Selection(
        ROUTES,
        string="Answered",
        required=True,
        readonly=True,
        index=True,
        help="Without the AI: Phyllobit already knew the guide, the menu or the "
        "figure, and it cost nothing.",
    )
    guide_id = fields.Many2one(
        "phyllobit.ai.guide",
        string="Guide Offered",
        readonly=True,
        ondelete="set null",
        index="btree_not_null",
    )
    tools = fields.Char(string="How", readonly=True, help="What the AI used to answer.")
    criterion = fields.Text(readonly=True, help="What was counted to give the figure.")
    screen = fields.Char(readonly=True)
    error = fields.Char(readonly=True)
    ai_model = fields.Char(string="AI Model", readonly=True)
    requests = fields.Integer(readonly=True)
    input_tokens = fields.Integer(readonly=True)
    output_tokens = fields.Integer(readonly=True)
    cache_write_tokens = fields.Integer(readonly=True)
    cache_read_tokens = fields.Integer(readonly=True)
    cost = fields.Float(
        string="Cost (USD)",
        digits=(16, 5),
        readonly=True,
        help="An estimate based on the tokens and the price list in the settings; the "
        "provider's invoice is the reference.",
    )
    seconds = fields.Float(digits=(16, 1), readonly=True)
    followed = fields.Integer(
        readonly=True, help="Times that it has gone on, in a form that it opened."
    )
    rating = fields.Selection(RATINGS, readonly=True)
    comment = fields.Char(string="What Was Missing", readonly=True)

    # -------------------------------------------------------------- the assistant

    @api.model
    def _write_down(self, values):
        """Keep a question of the user of the session."""
        # sudo: the users do not write the usage, the assistant does it for them.
        return self.sudo().create(
            values | {"user_id": self.env.uid, "company_id": self.env.company.id}
        )

    @api.model
    def _write_down_local(self, question="", conversation="", answer="", code="", **kw):
        """The browser has answered by itself, with a guide, a menu or a figure."""
        # As the user: a guide of other groups is not found.
        guide = self.env["phyllobit.ai.guide"].search([("code", "=", code)], limit=1)
        return self._write_down(
            {
                "question": str(question)[:4000] or "?",
                "conversation": str(conversation)[:64],
                "answer": str(answer)[:1000],
                "route": "local" if answer else "none",
                "guide_id": guide.id,
                "screen": str(kw.get("screen") or "")[:120],
            }
        ).id

    @api.model
    def _get_opening(self, log_id):
        """The question of this user that has just opened a form to go on there."""
        since = fields.Datetime.now() - relativedelta(minutes=MAX_OPEN_MINUTES)
        domain = [
            ("id", "=", log_id if type(log_id) is int else 0),
            ("user_id", "=", self.env.uid),
            ("route", "=", "ai"),
            ("followed", "<", MAX_FOLLOWED),
            ("create_date", ">=", since),
        ]
        # sudo: the same as in _write_down.
        return self.sudo().search(domain, limit=1)

    def _go_on(self, values):
        """The same question, answered in the form that it has opened: it is one."""
        self.ensure_one()
        joined = {
            name: ", ".join(dict.fromkeys(filter(None, (self[name], values[name]))))
            for name in ("tools", "criterion")
        }
        used = {name: self[name] + values[name] for name in USED}
        self.write(
            {
                **used,
                **joined,
                "answer": values["answer"] or self.answer,
                "error": values["error"],
                "followed": self.followed + 1,
            }
        )
        return self

    def _get_turns(self, conversation):
        """The last turns of a conversation, the oldest first.

        ``self`` is the question that goes on, if any: only what was before it.
        """
        since = fields.Datetime.now() - relativedelta(minutes=MAX_MINUTES)
        domain = [
            ("conversation", "=", conversation or "-"),
            ("user_id", "=", self.env.uid),
            ("create_date", ">=", since),
            ("answer", "not in", [False, ""]),
        ]
        domain += [("id", "<", self.id)] if self else []
        # sudo: only the ones of the user, whatever the browser says.
        return self.sudo().search(domain, limit=MAX_TURNS).sorted("id")

    def _tell_how(self):
        """How the last answers were worked out, for a question that goes on with them:
        «and in November?»."""
        lines = []
        for turn in self[-MAX_WORKED_OUT:]:
            how = [turn.tools, turn.criterion, turn.guide_id.code]
            told = " — ".join(" ".join(text.split()) for text in how if text)
            if told:
                lines.append(f"- «{turn.question[:120]}»: {told[:600]}")
        return "\n".join(lines)

    @api.model
    def _rate(self, log_id, rating="", comment="", **kw):
        domain = [("id", "=", int(log_id or 0)), ("user_id", "=", self.env.uid)]
        # sudo: the same as in _write_down.
        log = self.sudo().search(domain, limit=1)
        if log and rating in dict(RATINGS):
            log.write({"rating": rating, "comment": str(comment or "")[:500]})

    @api.model
    def _count_today(self):
        """The questions that the user has asked the AI today."""
        today = fields.Date.context_today(self)
        # sudo: the quota is counted for everybody in the same way.
        return self.sudo().search_count(
            [
                ("user_id", "=", self.env.uid),
                ("route", "=", "ai"),
                # The administrator who measures the hits can go on asking.
                ("tools", "!=", "test"),
                ("create_date", ">=", today),
            ]
        )

    @api.model
    def _get_month_cost(self):
        """Dollars spent this month, by everybody."""
        start = fields.Date.today().replace(day=1)
        # sudo: the limit is for the whole database.
        [(cost,)] = self.sudo()._read_group(
            [("create_date", ">=", start)], aggregates=["cost:sum"]
        )
        return cost or 0.0

    # ---------------------------------------------------------- the administrator

    def action_teach(self):
        """The assistant will know this question by itself the next time."""
        if len(self) == 1 and not self.guide_id:
            # The administrator says which guide it is.
            return self.env["phyllobit.ai.teach"]._get_open_action(self.question)
        questions = self.filtered("guide_id")
        if not questions:
            raise UserError(
                self.env._(
                    "These questions did not end in a guide: there is nothing to teach."
                )
            )
        for log in questions:
            log.guide_id._learn(log.question)
        return self.env["phyllobit.ai.guide"]._get_learned_notice()

    @api.autovacuum
    def _gc_old_logs(self):
        """The questions are kept for the days of the settings (0: always)."""
        days = self.env["phyllobit.ai.service"]._get_number_setting("retention_days")
        if days > 0:
            limit = fields.Datetime.now() - relativedelta(days=days)
            self.search([("create_date", "<", limit)]).unlink()
