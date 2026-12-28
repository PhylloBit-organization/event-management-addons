# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .. import lib

# Each one is a request to the AI.
MAX_AT_ONCE = 60


class PhyllobitAiQuestion(models.Model):
    """A question whose right answer is known, to measure how often the AI is right.

    To run them after a change in the data, in the guides or in the model. The AI
    only chooses the tool: nothing is worked out nor opened.
    """

    _name = "phyllobit.ai.question"
    _description = "Accuracy Question of the Assistant"
    _order = "lang, id"
    _rec_name = "question"

    question = fields.Char(required=True)
    lang = fields.Selection(
        selection=lambda self: self.env["res.lang"].get_installed(),
        string="Language",
        help="Empty: any language.",
    )
    tool = fields.Selection(
        selection=[(name, name) for name in lib.ai.tools.NAMES],
        string="Right Tool",
        required=True,
        default="count_records",
    )
    expected = fields.Text(
        string="Right Answer",
        required=True,
        default="{}",
        help='JSON with what the tool should receive: {"dataset": "vendor_bills", '
        '"period": "this_month"}. Only what is written here is compared.',
    )
    active = fields.Boolean(default=True)
    state = fields.Selection(
        [("right", "Right"), ("wrong", "Wrong")],
        string="Result",
        readonly=True,
        copy=False,
    )
    got = fields.Text(string="What It Did", readonly=True, copy=False)
    checked_on = fields.Datetime(string="Last Time", readonly=True, copy=False)
    checked_model = fields.Char(string="AI Model", readonly=True, copy=False)

    @api.constrains("expected")
    def _check_expected(self):
        for question in self:
            try:
                right = isinstance(json.loads(question.expected), dict)
            except ValueError:
                right = False
            if not right:
                raise ValidationError(
                    self.env._("«%s»: the right answer is not JSON.", question.question)
                )

    def action_run(self):
        """Ask the AI these questions and see whether it does the right thing."""
        service = self.env["phyllobit.ai.service"]
        reason = service._why_no_ai(is_test=True)
        if reason:
            raise UserError(service._tell_reason(reason))
        if len(self) > MAX_AT_ONCE:
            raise UserError(
                self.env._(
                    "Choose at most %s questions: each one is a request.", MAX_AT_ONCE
                )
            )
        right = sum(question._run_one(service) for question in self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success" if right == len(self) else "warning",
                "message": self.env._(
                    "%(right)s of %(total)s are right (%(percent)s %%).",
                    right=right,
                    total=len(self),
                    percent=round(100 * right / (len(self) or 1)),
                ),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def _run_one(self, service):
        """:return: whether the first tool that the AI chooses is the right one"""
        self.ensure_one()
        service = service.with_context(lang=self.lang or self.env.lang)
        try:
            tool, values = service._choose_tool(self.question)
        except lib.ai.AiError as error:
            raise UserError(service._tell_error(error.code)) from error
        expected = json.loads(self.expected)
        right = tool == self.tool and lib.data_query.same_query(expected, values)
        self.write(
            {
                "state": "right" if right else "wrong",
                "got": f"{tool} {json.dumps(values, ensure_ascii=False)}",
                "checked_on": fields.Datetime.now(),
                "checked_model": service._get_model_name(),
            }
        )
        return right

    @api.model
    def _load_questions(self, module, package, questions):
        """The questions of a package, by their place in it."""
        self._load_records(
            [
                {
                    "xml_id": f"{module}.question_{package}_{index + 1}",
                    "values": {
                        "question": question["question"],
                        "tool": question["tool"],
                        "expected": json.dumps(question["values"], ensure_ascii=False),
                    },
                }
                for index, question in enumerate(questions)
            ]
        )
