# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError

from ..lib import usage
from .ai_data_query import start_of
from .ai_service import MANAGER_GROUP

# Rows of each list.
ROWS = 6
EMPTY = [False, ""]
# Nothing was broken: the AI was off or it did not want to answer.
NOT_A_FAILURE = [*EMPTY, "off", "no_key", "limit", "quota", "refusal", "empty"]


class PhyllobitAiOverview(models.AbstractModel):
    """Whom the frog helps and what it is missing: the screen of its administrators.

    Everything is read with their permissions and companies. It says how many users
    there are, and never who they are.
    """

    _name = "phyllobit.ai.overview"
    _description = "Assistant Overview"

    @api.model
    def get_overview(self, days=30):
        """What the screen draws, for a period that ends today."""
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(
                self.env._(
                    "Only the assistant's administrators can see how it is used."
                )
            )
        tz = self.env.context.get("tz") or self.env.user.tz or "UTC"
        return self.with_context(tz=tz)._get_overview(
            days if days in usage.PERIODS else 30
        )

    @api.model
    def _get_overview(self, days):
        today = fields.Date.context_today(self)
        spans = usage.columns(today, days)
        first = spans[0][0]
        dates = self._get_dates(first, today)
        both = self._get_dates(first - timedelta(days=days), today)
        runs = self._count_days("phyllobit.ai.guide.run", "state", both)
        questions = self._count_days("phyllobit.ai.log", "route", both)
        columns = zip(
            spans,
            usage.spread(runs, spans),
            usage.spread(questions, spans),
            strict=True,
        )
        return {
            "days": days,
            "periods": list(usage.PERIODS),
            "domain": dates,
            "is_new": not (runs or questions) and self._is_new(),
            "people": self._count_people(dates),
            "runs": usage.split(runs, first),
            "questions": usage.split(questions, first),
            "columns": [
                {
                    "start": fields.Date.to_string(start),
                    "end": fields.Date.to_string(end),
                    "domain": self._get_dates(start, end),
                    "runs": run_count,
                    "questions": question_count,
                }
                for (start, end), run_count, question_count in columns
            ],
            "ratings": self._count_ratings(dates),
            "cost": self._get_cost(),
            "failure": self._get_failure(dates),
            "guides": self._get_guides(dates),
            "stuck": self._get_stuck(dates),
            "unanswered": self._get_unanswered(dates),
            "comments": self._get_comments(dates),
        }

    @api.model
    def _get_dates(self, start, end):
        """The domain of some days, which are the days of the user."""
        tz = self.env.context["tz"]
        return [
            ("create_date", ">=", start_of(start, tz)),
            ("create_date", "<", start_of(end + timedelta(days=1), tz)),
        ]

    @api.model
    def _get_day(self, record):
        moment = fields.Datetime.context_timestamp(record, record.create_date)
        return fields.Date.to_string(moment)

    # --------------------------------------------------------------- the figures

    @api.model
    def _count_days(self, model, kind, dates):
        """``[(day, kind, number)]``"""
        rows = self.env[model]._read_group(
            dates, ["create_date:day", kind], ["__count"]
        )
        return [(moment.date(), value, number) for moment, value, number in rows]

    @api.model
    def _is_new(self):
        """Nobody has used the assistant yet."""
        return not any(
            self.env[model].search_count([], limit=1)
            for model in ("phyllobit.ai.guide.run", "phyllobit.ai.log")
        )

    @api.model
    def _count_people(self, dates):
        people = self.env["res.users"]
        for model in ("phyllobit.ai.guide.run", "phyllobit.ai.log"):
            for (user,) in self.env[model]._read_group(dates, ["user_id"]):
                people |= user
        return len(people)

    @api.model
    def _count_ratings(self, dates):
        ratings = {"good": 0, "bad": 0}
        for model in ("phyllobit.ai.guide.run", "phyllobit.ai.log"):
            for rating, number in self.env[model]._read_group(
                [*dates, ("rating", "!=", False)], ["rating"], ["__count"]
            ):
                ratings[rating] += number
        return ratings

    @api.model
    def _get_cost(self):
        """What the AI costs this month, which is what its limit is for."""
        Service = self.env["phyllobit.ai.service"]
        return {
            "month": self.env["phyllobit.ai.log"]._get_month_cost(),
            "limit": Service._get_number_setting("monthly_limit"),
            "is_on": Service._why_no_ai(is_test=True) not in ("off", "no_key"),
        }

    @api.model
    def _get_failure(self, dates):
        """What is wrong with the AI, until it answers again."""
        Log = self.env["phyllobit.ai.log"]
        failures = [*dates, ("error", "not in", NOT_A_FAILURE)]
        last = Log.search(failures, limit=1)
        works = [("id", ">", last.id), ("route", "=", "ai"), ("error", "in", EMPTY)]
        if not last or Log.search_count(works, limit=1):
            return False
        return {
            "times": Log.search_count(failures),
            "text": self.env["phyllobit.ai.service"]._tell_error(last.error),
        }

    # ----------------------------------------------------------------- the lists

    @api.model
    def _get_guides(self, dates):
        """The guides that are followed the most."""
        rows = self.env["phyllobit.ai.guide.run"]._read_group(
            [*dates, ("guide_id", "!=", False)], ["guide_id"], ["__count"]
        )
        rows.sort(key=lambda row: (-row[1], row[0].name))
        return [
            {"id": guide.id, "name": guide.name, "times": times}
            for guide, times in rows[:ROWS]
        ]

    @api.model
    def _get_stuck(self, dates):
        """The steps to look at: the frog does not find them, or the users leave."""

        def count(step, domain):
            return self.env["phyllobit.ai.guide.run"]._read_group(
                [*dates, ("guide_id", "!=", False), (step, "not in", EMPTY), *domain],
                ["guide_id", step],
                ["__count"],
            )

        lost = count("lost_step", [])
        left = count("last_step", [("state", "=", "left"), ("lost_step", "in", EMPTY)])
        rows = usage.stuck(lost, left, ROWS)
        return [
            {
                "id": guide.id,
                "name": guide.name,
                "step": self._tell_step(guide, step),
                "times": times,
                "is_lost": is_lost,
            }
            for guide, step, times, is_lost in rows
        ]

    @api.model
    def _tell_step(self, guide, code):
        """What the frog says in a step. It may not be in the guide any more."""
        steps = guide._get_definition()["steps"]
        texts = {step["id"]: step["text"].replace("**", "") for step in steps}
        return texts.get(code) or code

    @api.model
    def _get_unanswered(self, dates):
        """What the users ask and the frog does not know, until it is taught."""
        logs = self.env["phyllobit.ai.log"].search(
            [*dates, ("route", "=", "none"), ("error", "in", NOT_A_FAILURE)], limit=500
        )
        guides = self.env["phyllobit.ai.guide"].search([("learned", "not in", EMPTY)])
        known = [phrase for guide in guides for phrase in guide._get_learned()]
        questions = [(log.question, self._get_day(log)) for log in logs]
        return usage.repeated(questions, known, ROWS)

    @api.model
    def _get_comments(self, dates):
        """What the users said that was missing, the last ones first."""
        said = [*dates, "|", ("rating", "=", "bad"), ("comment", "not in", EMPTY)]
        runs = self.env["phyllobit.ai.guide.run"].search(said, limit=ROWS)
        logs = self.env["phyllobit.ai.log"].search(said, limit=ROWS)
        rows = [(run, {"title": run.name, "guide_id": run.guide_id.id}) for run in runs]
        rows += [(log, {"title": log.question, "log_id": log.id}) for log in logs]
        rows.sort(key=lambda row: row[0].create_date, reverse=True)
        return [
            {
                "key": f"{record._name},{record.id}",
                "comment": record.comment or "",
                "day": self._get_day(record),
                **values,
            }
            for record, values in rows[:ROWS]
        ]
