# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import time
from contextlib import closing, contextmanager
from datetime import datetime, timedelta

import pytz
from dateutil.relativedelta import relativedelta
from psycopg2.errors import QueryCanceled

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.osv.expression import AND, normalize_domain
from odoo.tools import html2plaintext
from odoo.tools.misc import format_amount, format_date, formatLang
from odoo.tools.safe_eval import safe_eval

from ..lib import data_query, names, periods
from ..lib.data_query import QueryError
from ..lib.guide_schema import menus_of

# A question cannot keep the database busy.
MAX_MILLISECONDS = 8000
# Rows of a figure split by months, days…: the last ones.
MAX_DATES = 24
# Records with a name like the one that is said, and all of them to look for mistakes.
MAX_NAMES = 6
MAX_LOOK = 3000
MAX_TEXT = 160
# Records of a figure that Odoo does not keep: it is worked out one by one.
MAX_LIVE = 500
ME = ("me", "myself", "yo", "mí", "mi")
# Whose a record can be.
OWNERS = ("res.users", "hr.employee")


def start_of(day, tz):
    """The moment when a day starts in a time zone, as Odoo keeps the dates."""
    local = pytz.timezone(tz).localize(datetime.combine(day, datetime.min.time()))
    return fields.Datetime.to_string(local.astimezone(pytz.utc))


class PhyllobitAiDataModel(models.Model):
    """How the questions are worked out: with the ORM, as the user, and only reading.

    The answer is a card with everything already written (the figure, what has been
    counted and the way to see it in Odoo): neither the AI nor the browser work out
    anything.
    """

    _inherit = "phyllobit.ai.data_model"

    @contextmanager
    def _read_only(self):
        """The database itself refuses to write while the assistant reads."""
        cr = self.env.cr
        self.env.flush_all()
        try:
            with closing(cr.savepoint(flush=False)):
                cr.execute("SET LOCAL transaction_read_only = on")
                cr.execute("SET LOCAL statement_timeout = %s", [MAX_MILLISECONDS])
                yield
        except QueryCanceled as error:
            raise data_query.TooMuch(
                "There is too much data. Ask for a shorter period."
            ) from error

    # -------------------------------------------------------------- the questions

    def _run(self, values, title=""):
        """Count, add up, split or compare.

        :param dict values: see :func:`data_query.check_query`
        :param title: the name of the card, instead of the one of the data
        :raise QueryError: when the question is wrong
        """
        definition = self._get_asked_definition()
        query = data_query.check_query(definition, values)
        with self._read_only():
            if query["compare"]:
                card = self._compare(definition, query)
            elif query["group"]:
                card = self._split(definition, query)
            else:
                card = self._figure(definition, query)
        card["title"] = title or definition["name"]
        return card

    @api.model
    def _get_counts(self):
        """What the frog can count for this user, for the browser."""
        return [
            {
                "code": data_query.COUNT + data.code,
                "kind": "query",
                "name": data._get_count_name(),
                # What the user has to say.
                "words": data.name,
                "sequence": data.sequence,
                "personal": data._is_personal(),
            }
            for data in self._get_all()
            if data.can_count and data._is_allowed()
        ]

    def _get_count_name(self):
        self.ensure_one()
        return self.env._("Number of %s", names.inside(self.name))

    def _is_personal(self):
        """Each record is of a user or an employee: «how many do I have» asks for the
        ones of who asks, and not for all of them."""
        self.ensure_one()
        known = self._get_records_model()._fields
        filters = {line.name for line in self.field_ids if line.can_filter}
        return any(known[name].comodel_name in OWNERS for name in filters & set(known))

    @api.model
    def _run_count(self, code):
        """«How many vendor bills are there»: all the records of some data."""
        data = self._by_code(code.removeprefix(data_query.COUNT))
        if not data.can_count:
            raise AccessError(self.env._("That question isn't available to you."))
        data = data.with_env(self.env(su=False))
        return data._run({}, title=data._get_count_name())

    def _run_top(self, values):
        """The first ones of a ranking: groups, or records by one of their figures."""
        if values.get("group_by"):
            return self._run(values)
        name = data_query.check_rank(
            self._get_asked_definition(), values.get("measure")
        )
        values = {key: values[key] for key in values if key != "measure"}
        return self._run_find(dict(values, fields=[name] if name else []), rank=name)

    def _run_find(self, values, title="", rank=""):
        """Some records with the fields that are asked for.

        :param title: the name of the card, instead of the one of the data
        :param rank: the figure of a ranking; the date of the data by default
        """
        definition = self._get_asked_definition()
        shows = data_query.check_shows(definition, values.get("fields") or [])
        query = data_query.check_query(
            definition, {key: values[key] for key in values if key != "fields"}
        )
        with self._read_only():
            card = self._find(definition, query, shows, values.get("text"), rank)
        card["title"] = title or definition["name"]
        return card

    def _find_named(self, text):
        """The records that can be the one that is said: ``[(id, name, score)]``.

        :raise QueryError: when there is none
        """
        self._get_asked_definition()
        Model = self._get_records_model()
        with self._read_only():
            found = self._look_for(Model, text, self._get_base_domain())
        if not found:
            raise QueryError(f"There is nothing called '{text}'.")
        return found

    def _get_options(self, text, found):
        """A card with some records, for the user to press the good one."""
        ids = [key for key, _name, _score in found]
        return {
            "kind": "records",
            "title": self.sudo().name,
            "what": "",
            "figure": self._tell_number(len(found), "integer"),
            "criterion": f"«{text}»",
            "rows": [
                {"label": name, "values": [], "res_id": key}
                for key, name, _score in found
            ],
            "more": len(found) >= MAX_NAMES,
            "action": self._get_action([("id", "in", ids)]),
        }

    def _get_asked_definition(self):
        definition = self._get_definition()
        if not definition["allowed"]:
            raise AccessError(self.env._("You don't have access to that information."))
        return definition

    def _get_view_action(self, values, view="list"):
        """Open the records of a question, without working out anything."""
        definition = self._get_asked_definition()
        query = data_query.check_query(definition, values)
        with self._read_only():
            domain, _notes = self._get_condition(definition, query)
        return self._get_action(domain, view, self._get_group_by(query))

    def _get_group_by(self, query):
        """How the list of Odoo is grouped to see the same as in the answer."""
        group, unit = query["group"], query["unit"]
        if not group or group == data_query.EACH:
            return []
        return [f"{group}:{unit}" if unit else group]

    # -------------------------------------------------------------- the conditions

    def _get_condition(self, definition, query, dates=None):
        """The domain of a question and how it is told.

        :return: ``(domain, notes)``
        """
        domains, live = [self._get_base_domain()], []
        notes = [definition["criterion"]]
        dates = dates or (self._get_dates(query["period"]) if query["period"] else None)
        if dates:
            field = definition["fields"].get(query["date_field"], {})
            domains.append(self._get_date_domain(query["date_field"], dates))
            label = field.get("label") or self._get_label(query["date_field"])
            notes.append(f"{label}: {self._tell_dates(dates)}")
        for item in query["filters"]:
            domain, note = self._get_filter(definition, item)
            can_search = definition["fields"][item["field"]].get("searchable", True)
            (domains if can_search else live).append(domain)
            notes.append(note)
        if len(self.env.user.sudo().company_ids) > 1:
            companies = ", ".join(self.env.companies.sudo().mapped("name"))
            notes.append(
                self.env._("Company: %s", companies)
                if len(self.env.companies) == 1
                else self.env._("Companies: %s", companies)
            )
        domain = AND(domains)
        if live:
            records = self._read_live(domain).filtered_domain(AND(live))
            domain = [("id", "in", records.ids)]
        return domain, notes

    def _read_live(self, domain):
        """The records of a figure that is worked out for each one: not too many."""
        records = self._get_records_model().search(domain, limit=MAX_LIVE + 1)
        if len(records) > MAX_LIVE:
            raise data_query.TooMuch(
                "Odoo works out that figure record by record, and there are too many. "
                "Ask for less with a filter or a period."
            )
        return records

    def _get_label(self, name):
        Model = self._get_records_model()
        return Model.fields_get([name], ["string"]).get(name, {}).get("string", name)

    def _get_dates(self, text):
        """The two dates of a period, for the day and the week of the user."""
        today = fields.Date.context_today(self._get_records_model())
        lang = self.env["res.lang"]._get_data(code=self.env.lang or "en_US")
        try:
            return periods.resolve(text, today, int(lang.week_start or 1))
        except ValueError as error:
            raise QueryError(
                f"'{text}' is not a period: {', '.join(periods.TOKENS)}, or "
                f"{periods.EXAMPLES}"
            ) from error

    def _get_date_domain(self, name, dates):
        """The records of some days, which are the days of the user."""
        Model = self._get_records_model()
        start, end = dates
        if Model._fields[name].type == "date":
            domain = [(name, ">=", fields.Date.to_string(start))] if start else []
            return domain + ([(name, "<=", fields.Date.to_string(end))] if end else [])
        tz = Model.env.context["tz"]
        domain = [(name, ">=", start_of(start, tz))] if start else []
        after = end and start_of(end + timedelta(days=1), tz)
        return domain + ([(name, "<", after)] if after else [])

    def _tell_dates(self, dates):
        """«December 2026», «from 1 to 15 November»… in the language of the user."""
        start, end = dates
        if not start:
            return self.env._("until %s", self._tell_day(end))
        if not end:
            return self.env._("since %s", self._tell_day(start))
        unit = periods.whole_unit(start, end)
        if unit:
            return self._tell_unit(start, unit)
        return f"{self._tell_day(start)} – {self._tell_day(end)}"

    def _tell_day(self, day):
        return format_date(self.env, day, date_format="d MMM yyyy")

    def _tell_unit(self, start, unit):
        """The name of the year, the quarter, the month… that starts that day."""
        formats = {"year": "yyyy", "quarter": "QQQ yyyy", "month": "MMMM yyyy"}
        if unit == "week":
            return self.env._("week of %s", self._tell_day(start))
        if unit not in formats:
            return self._tell_day(start)
        return format_date(self.env, start, date_format=formats[unit])

    def _get_filter(self, definition, item):
        """The domain of a filter and how it is told."""
        name, operator, values = item["field"], item["operator"], item["values"]
        field = definition["fields"][name]
        label, kind = field["label"], field["type"]
        if kind == data_query.CONDITION:
            domain = normalize_domain(self._read_domain(field["domain"]))
            if values[0]:
                return domain, label
            return ["!", *domain], self.env._("not %s", label)
        if operator in data_query.FILLED:
            told = (
                self.env._("with %s", label)
                if operator == "filled"
                else self.env._("without %s", label)
            )
            return [(name, data_query.FILLED[operator], False)], told
        if operator == "in_period":
            dates = self._get_dates(values[0])
            told = f"{label}: {self._tell_dates(dates)}"
            return self._get_date_domain(name, dates), told
        if operator == "contains":
            return [(name, "ilike", values[0])], f"{label}: «{values[0]}»"
        if operator in data_query.COMPARES:
            sign = data_query.COMPARES[operator]
            return self._get_comparison(name, field, sign, values[0])
        if kind == "boolean":
            told = self.env._("yes") if values[0] else self.env._("no")
            return [(name, "=", values[0])], f"{label}: {told}"
        told = values
        if kind in data_query.RELATIONS:
            found = [self._get_related(name, value) for value in values]
            values, told = [key for key, _n in found], [text for _key, text in found]
        elif kind == "selection":
            told = [field["values"][value] for value in values]
        elif kind in data_query.NUMBERS:
            told = [self._tell_number(value, kind) for value in values]
            values = [-value for value in values] if field["opposite"] else values
        text = ", ".join(told)
        if operator == "is_not":
            text = self.env._("not %s", text)
        return [(name, data_query.EQUALS[operator], values)], f"{label}: {text}"

    def _get_comparison(self, name, field, sign, value):
        """«More than 3,000»; Odoo keeps some of the amounts with a minus."""
        kind = field["type"]
        if kind in data_query.DATES:
            start, end = self._get_dates(value)
            day = start if sign in (">=", "<") else end
            if not day:
                raise QueryError(f"'{value}' is not a day")
            dates = {
                ">": (day + timedelta(days=1), None),
                ">=": (day, None),
                "<": (None, day - timedelta(days=1)),
                "<=": (None, day),
            }[sign]
            told = f"{field['label']}: {self._tell_dates(dates)}"
            return self._get_date_domain(name, dates), told
        told = f"{field['label']} {sign} {self._tell_number(value, kind)}"
        if field["opposite"]:
            opposite = {">": "<", ">=": "<=", "<": ">", "<=": ">="}[sign]
            return [(name, opposite, -value)], told
        return [(name, sign, value)], told

    # ------------------------------------------------------------- the names said

    def _get_related(self, name, value):
        """The record of a filter by its name: ``(id, name)``."""
        Model = self._get_records_model()
        Related = Model.env[Model._fields[name].comodel_name]
        if value.lower() in ME:
            mine = self._get_mine(Related)
            if mine:
                return mine.id, mine.sudo().display_name
        return self._choose(value, self._look_for(Related, value), Related)

    def _get_mine(self, Model):
        """The user who asks, as a user, as a contact or as an employee."""
        user = self.env.user
        if Model._name == "res.users":
            return user
        if Model._name == "res.partner":
            return user.partner_id
        if Model._name == "hr.employee" and "employee_id" in user._fields:
            return user.employee_id
        return Model.browse()

    def _look_for(self, Model, text, domain=()):
        """``[(id, name, how much it is that one)]``, also with a mistake in it."""
        domain = list(domain)
        found = Model.name_search(text, domain, "ilike", 60)
        words = names.plain(text).split()
        if not found and len(words) > 1:
            each = [
                [("display_name", "ilike", word)] for word in words if len(word) > 2
            ]
            records = Model.search(AND([domain, *each]), limit=60)
            found = [(record.id, record.display_name) for record in records]
        ranked = names.rank(text, found, MAX_NAMES)
        if ranked:
            return ranked
        if found:
            # Found by something else: a tax number, an e-mail, a reference…
            return [(key, name, 0.6) for key, name in found[:MAX_NAMES]]
        if Model.search_count(domain, limit=MAX_LOOK + 1) > MAX_LOOK:
            return []
        everything = Model.search(domain)
        options = [(record.id, record.display_name) for record in everything]
        return names.rank(text, options, MAX_NAMES)

    def _get_detail(self, record):
        """What tells a record from the others when its name is not enough.

        «21% B» and «21% BI» are two taxes: only their description says which one is for
        investment goods, and only the company says which one is the usual one.
        """
        if record._name != "account.tax":
            return ""
        parts = []
        if record.description:
            parts.append(" ".join(html2plaintext(record.description).split()))
        company = record.company_id.sudo()  # the taxes that it uses if nobody says
        if record in company.account_purchase_tax_id | company.account_sale_tax_id:
            parts.append(self.env._("the usual one"))
        return ", ".join(parts)

    def _choose(self, text, found, Model=None):
        """``(id, name)`` of the one that is said.

        :param Model: where they are, to tell apart the ones with a similar name
        """
        if not found:
            raise QueryError(f"There is nothing called '{text}'.")
        first = names.only_one(found)
        if not first:
            options = []
            for key, name, _score in found:
                detail = self._get_detail(Model.browse(key)) if Model else ""
                options.append(f"{name} ({detail})" if detail else name)
            options = "; ".join(options)
            raise QueryError(
                f"'{text}' can be several: {options}. Call it again with the whole "
                "name of the right one if what the user has said makes it clear (a "
                "tax by its rate: the ordinary one for the line). If not, ask them "
                "which one."
            )
        return first[0], first[1]

    # ----------------------------------------------------------------- the figures

    def _fix_currency(self, name, domain):
        """Amounts of several currencies cannot be added: the main one is.

        :return: ``(domain, currency, notes)``
        """
        Model = self._get_records_model()
        field = Model._fields.get(name)
        if not field or field.type != "monetary":
            return domain, None, []
        currency_field = Model._fields[field.get_currency_field(Model)]
        if currency_field.store and currency_field.column_type:
            order = "__count desc"
            name = currency_field.name
            groups = Model._read_group(domain, [name], ["__count"], order=order)
            groups = [(currency, number) for currency, number in groups if currency]
            if len(groups) < 2:
                currency = groups[0][0] if groups else self.env.company.currency_id
                return domain, currency, []
            others = sum(number for _currency, number in groups[1:])
            condition = [(name, "=", groups[0][0].id)]
        else:
            currencies = self.env.companies.sudo().mapped("currency_id")
            if len(currencies) < 2 or "company_id" not in Model._fields:
                return domain, currencies[:1], []
            same = self.env.companies.sudo().filtered(
                lambda company: company.currency_id == self.env.company.currency_id
            )
            condition = [("company_id", "in", same.ids)]
            groups = [(self.env.company.currency_id, 0)]
            others = Model.search_count(domain) - Model.search_count(
                AND([domain, condition])
            )
        currency = groups[0][0]
        note = self.env._(
            "only in %(currency)s (%(number)s in other currencies)",
            currency=currency.name,
            number=self._tell_number(others, "integer"),
        )
        return AND([domain, condition]), currency, [note]

    def _get_aggregate(self, definition, query):
        """``(spec for _read_group, sign)`` of what is worked out."""
        operation, name = query["operation"], query["measure"]
        if operation == "count":
            return "__count", 1
        sign = 1
        if definition["fields"][name]["opposite"]:
            sign = -1
            operation = {"min": "max", "max": "min"}.get(operation, operation)
        return f"{name}:{operation}", sign

    def _read_figures(self, definition, query, domain, by, specs, **options):
        """``_read_group``, also for the figures that Odoo does not keep.

        :param options: ``limit`` and ``order``, by the only spec or by the group
        """
        Model = self._get_records_model()
        if not definition["fields"].get(query["measure"], {}).get("live"):
            return Model._read_group(domain, by, specs, **options)
        records = self._read_live(domain)
        if not by:
            return [tuple(self._work_out(records, spec) for spec in specs)]
        order, limit = options["order"], options["limit"]
        is_ranking = order.startswith(specs[0])
        if by == [data_query.EACH]:
            groups = [(record, record) for record in records]
        else:
            groups = Model._read_group(
                [("id", "in", records.ids)],
                by,
                ["id:recordset"],
                order=None if is_ranking else order,
            )
        rows = [
            (key, *(self._work_out(some, spec) for spec in specs))
            for key, some in groups
        ]
        if is_ranking:
            rows.sort(key=lambda row: row[1], reverse=" desc" in order)
        return rows[:limit]

    def _work_out(self, records, spec):
        """The figure of some records, by the spec of ``_read_group``."""
        name, _sep, operation = spec.partition(":")
        if name == "__count":
            return len(records)
        values = [record[name] for record in records] or [0]
        if operation == "avg":
            return sum(values) / len(values)
        return {"sum": sum, "min": min, "max": max}[operation](values)

    def _tell_operation(self, definition, query):
        """«Total: Amount without tax»; nothing when it only counts."""
        if query["operation"] == "count":
            return ""
        operation = {
            "sum": self.env._("Total"),
            "avg": self.env._("Average"),
            "min": self.env._("Lowest"),
            "max": self.env._("Highest"),
        }[query["operation"]]
        return f"{operation}: {definition['fields'][query['measure']]['label']}"

    def _figure(self, definition, query):
        """One figure."""
        domain, notes = self._get_condition(definition, query)
        domain, currency, more = self._fix_currency(query["measure"], domain)
        spec, sign = self._get_aggregate(definition, query)
        [(value, number)] = self._read_figures(
            definition, query, domain, [], [spec, "__count"]
        )
        kind = self._get_kind(definition, query)
        if query["operation"] != "count":
            more = [*more, self._tell_records(number)]
        return {
            "kind": "figure",
            "what": self._tell_operation(definition, query),
            "figure": self._tell_number(sign * (value or 0), kind, currency),
            "criterion": self._tell(notes + more),
            "rows": [],
            "action": self._get_action(domain),
        }

    def _split(self, definition, query):
        """A figure split by a field, with its total."""
        domain, notes = self._get_condition(definition, query)
        domain, currency, more = self._fix_currency(query["measure"], domain)
        spec, sign = self._get_aggregate(definition, query)
        kind = self._get_kind(definition, query)
        group, unit = query["group"], query["unit"]
        by = f"{group}:{unit}" if unit else group
        if unit:
            order, limit = f"{by} desc nulls last", MAX_DATES
        else:
            down = (query["order"] == "most") == (sign > 0)
            order = f"{spec} {'desc' if down else 'asc'} nulls last"
            limit = query["limit"]
        found = self._read_figures(
            definition, query, domain, [by], [spec], limit=limit + 1, order=order
        )
        shown = found[:limit]
        if unit:
            # In the order of the calendar.
            shown.reverse()
        [(total, number)] = self._read_figures(
            definition, query, domain, [], [spec, "__count"]
        )
        values = [sign * (value or 0) for _key, value in shown]
        rows = [
            {
                "label": self._tell_group(definition, group, unit, key),
                "value": self._tell_number(value, kind, currency),
                "domain": AND([domain, self._get_group_domain(group, unit, key)]),
            }
            for (key, _value), value in zip(shown, values, strict=True)
        ]
        if group == data_query.EACH:
            for (record, _value), row in zip(shown, rows, strict=True):
                row["res_id"] = record.id
        if query["operation"] == "count" and not unit and set(values) == {1}:
            # One of each («who has checked in»): only their names matter.
            for row in rows:
                row["value"] = ""
        else:
            self._add_shares(rows, values)
            is_whole = query["operation"] in ("count", "sum")
            if is_whole and definition["fields"].get(group, {}).get("type") != (
                "many2many"
            ):
                self._add_parts(rows, values, sign * (total or 0))
        what = [self._tell_operation(definition, query)]
        if group != data_query.EACH:
            label = names.inside(definition["fields"][group]["label"])
            what.append(self.env._("by %s", label))
        return {
            "kind": "table",
            "what": " · ".join(text for text in what if text),
            "figure": self._tell_number(sign * (total or 0), kind, currency),
            "criterion": self._tell([*notes, *more, self._tell_records(number)]),
            "rows": rows,
            "more": len(found) > limit,
            "action": self._get_action(domain, group_by=self._get_group_by(query)),
        }

    def _compare(self, definition, query):
        """The same figure in two periods."""
        spec, sign = self._get_aggregate(definition, query)
        kind = self._get_kind(definition, query)
        dates = self._get_dates(query["period"])
        if query["compare"] in periods.BEFORE:
            if not all(dates):
                raise QueryError("a period without an end has no previous one")
            other = periods.BEFORE[query["compare"]](*dates)
        else:
            other = self._get_dates(query["compare"])
        sides = []
        for side in (dates, other):
            domain, notes = self._get_condition(definition, query, side)
            domain, currency, more = self._fix_currency(query["measure"], domain)
            [(value,)] = self._read_figures(definition, query, domain, [], [spec])
            sides.append((sign * (value or 0), currency, domain, notes + more))
        (value, currency, domain, notes), (before, old_currency, *_rest) = sides
        if currency != old_currency:
            raise QueryError("the two periods are in different currencies")
        change = (value - before) / abs(before) * 100 if before else None
        # The dates are told beside each figure.
        date_label = self._tell_dates(dates)
        top = max(abs(value), abs(before)) or 1
        return {
            "kind": "compare",
            "what": self._tell_operation(definition, query),
            "figure": self._tell_number(value, kind, currency),
            "period": date_label,
            "other": self._tell_number(before, kind, currency),
            "other_period": self._tell_dates(other),
            "difference": self._tell_signed(value - before, kind, currency),
            "change": ""
            if change is None
            else self.env._("%(change)s%%", change=self._tell_signed(change, "float")),
            "trend": (value > before) - (value < before),
            # The length of their bars.
            "share": round(abs(value) / top, 3),
            "other_share": round(abs(before) / top, 3),
            "criterion": self._tell([note for note in notes if date_label not in note]),
            "rows": [],
            "action": self._get_action(domain),
        }

    def _find(self, definition, query, shows, text, rank):
        """Some records, with their fields."""
        Model = self._get_records_model()
        dates = self._get_dates(query["period"]) if query["period"] else None
        domain, notes = self._get_condition(definition, query, dates)
        limit = query["limit"]
        if text:
            found = self._look_for(Model, text, domain)
            if not found:
                raise QueryError(
                    f"There is nothing called '{text}' in {definition['code']}."
                )
            first = names.only_one(found)
            found = [first] if first else found[:limit]
            records = Model.browse([key for key, _name, _score in found])
            total = len(records)
            notes.append(f"«{text}»")
            domain = AND([domain, [("id", "in", records.ids)]])
        else:
            field = definition["fields"].get(rank, {})
            is_down = (query["order"] == "most") != bool(field.get("opposite"))
            if field.get("live"):
                everything = self._read_live(domain).sorted(rank, reverse=is_down)
                records, total = everything[:limit], len(everything)
            else:
                order = self._get_order(query, dates)
                if rank:
                    order = f"{rank} {'desc' if is_down else 'asc'} nulls last"
                records = Model.search(domain, limit=limit, order=order)
                total = len(records)
                if total == limit:
                    total = Model.search_count(domain)
        return {
            "kind": "records",
            "what": "",
            "figure": self._tell_number(total, "integer"),
            "criterion": self._tell(notes),
            "rows": [
                {
                    "label": record.display_name,
                    "values": [
                        {
                            "label": definition["fields"][name]["label"],
                            "value": self._tell_value(definition, record, name),
                        }
                        for name in shows
                    ]
                    + self._tell_detail(record),
                    "res_id": record.id,
                }
                for record in records
            ],
            "more": total > len(records),
            "action": self._get_action(domain),
        }

    def _get_order(self, query, dates):
        """The last ones first; what is still to come, the nearest first."""
        name = query["date_field"]
        if not name:
            return None
        today = fields.Date.context_today(self._get_records_model())
        is_next = dates and dates[0] and dates[0] >= today
        way = "asc" if is_next or query["order"] == "least" else "desc"
        return f"{name} {way}, id desc"

    # ------------------------------------------------------------ how it is written

    def _tell(self, notes):
        """The criterion: what has been counted, always in sight."""
        notes = [note.strip(" .") for note in notes if note]
        return " · ".join(note[:1].upper() + note[1:] for note in notes)

    def _tell_records(self, number):
        text = self._tell_number(number, "integer")
        if number == 1:
            return self.env._("1 record")
        return self.env._("%s records", text)

    def _get_kind(self, definition, query):
        if query["operation"] == "count":
            return "integer"
        kind = definition["fields"][query["measure"]]["type"]
        # The average of whole numbers has decimals.
        return "float" if kind == "integer" and query["operation"] == "avg" else kind

    def _tell_number(self, value, kind, currency=None):
        if kind == "monetary" and currency:
            # Odoo puts an invisible sign after the minus: it is only for its PDF files.
            return format_amount(self.env, value, currency).replace("\ufeff", "")
        digits = 0 if kind == "integer" else 2
        return formatLang(self.env, value or 0, digits=digits)

    def _tell_signed(self, value, kind, currency=None):
        sign = "+" if value > 0 else ""
        return f"{sign}{self._tell_number(value, kind, currency)}"

    def _add_shares(self, rows, values):
        """The length of the bar of each row, from 0 to 1."""
        top = max((abs(value) for value in values), default=0)
        for row, value in zip(rows, values, strict=True):
            row["share"] = round(abs(value) / top, 3) if top else 0

    def _add_parts(self, rows, values, total):
        """How much of the total each row is: only when nothing takes away from it."""
        if total <= 0 or len(rows) < 2 or min(values) < 0:
            return
        for row, value in zip(rows, values, strict=True):
            part = formatLang(self.env, 100 * value / total, digits=1)
            row["part"] = self.env._("%s%%", part)

    def _tell_group(self, definition, name, unit, key):
        """The name of a group of a split figure."""
        if unit:
            if not key:
                return self.env._("Without a date")
            day = key.date() if isinstance(key, datetime) else key
            return self._tell_unit(day, unit)
        if name == data_query.EACH:
            return key.display_name
        field = definition["fields"][name]
        if field["type"] == "boolean":
            return self.env._("yes") if key else self.env._("no")
        if field["type"] == "selection":
            return field["values"].get(key) or self.env._("Not set")
        if isinstance(key, models.BaseModel):
            # sudo: the name of something that the user sees in the list all the same.
            key = key.sudo().display_name
        return key or self.env._("Not set")

    def _get_group_domain(self, name, unit, key):
        if not unit:
            value = key.id if isinstance(key, models.BaseModel) else key
            return [(name, "=", value or False)]
        if not key:
            return [(name, "=", False)]
        start = key.date() if isinstance(key, datetime) else key
        steps = {
            "day": relativedelta(days=1),
            "week": relativedelta(weeks=1),
            "month": relativedelta(months=1),
            "quarter": relativedelta(months=3),
            "year": relativedelta(years=1),
        }
        end = start + steps[unit] - timedelta(days=1)
        return self._get_date_domain(name, (start, end))

    def _tell_detail(self, record):
        detail = self._get_detail(record)
        return [{"label": self.env._("What it is"), "value": detail}] if detail else []

    def _tell_value(self, definition, record, name, size=MAX_TEXT):
        """The value of a field as the user reads it.

        :param size: how long a text can be
        """
        value, field = record[name], record._fields[name]
        info = definition["fields"][name]
        if field.type == "boolean":
            return self.env._("yes") if value else self.env._("no")
        if field.type in data_query.NUMBERS:
            value = -value if info["opposite"] else value
            currency = None
            if field.type == "monetary":
                currency = record[field.get_currency_field(record)]
            return self._tell_number(value, field.type, currency)
        if not value:
            return "—"
        if field.type == "selection":
            return info["values"].get(value, value)
        if field.type == "date":
            return self._tell_day(value)
        if field.type == "datetime":
            local = fields.Datetime.context_timestamp(record, value)
            return f"{self._tell_day(local.date())}, {local:%H:%M}"
        if isinstance(value, models.BaseModel):
            # sudo: the name of what is in a field that the user can read, as in a list.
            text = ", ".join(value[:5].sudo().mapped("display_name"))
            return f"{text}…" if len(value) > 5 else text
        text = html2plaintext(value) if field.type == "html" else str(value)
        text = " ".join(text.split())
        return f"{text[:size]}…" if len(text) > size else text

    # ---------------------------------------------------------------- «See in Odoo»

    def _get_action(self, domain, view="list", group_by=(), res_id=None):
        """Open the records of an answer, with the views of their own menu."""
        data = self.sudo()
        window = self._get_window()
        views = {kind: view_id for view_id, kind in window.views} if window else {}
        kinds = ["form"] if res_id else dict.fromkeys([view, "list", "form"])
        context = self._get_window_context(window)
        if group_by:
            context["group_by"] = list(group_by)
        action = {
            "type": "ir.actions.act_window",
            "name": data.name,
            "res_model": data.model_name,
            "views": [[views.get(kind) or False, kind] for kind in kinds],
            "context": context,
            "target": "current",
        }
        if res_id:
            return action | {"res_id": res_id}
        return action | {"domain": domain}

    def _get_window(self):
        """The action with the views of these records: the one of the first of its menus
        that is a list of them.

        A menu can open a screen of its own instead. Another one after it, even one that
        nobody sees, says then which list and which form the records have.
        """
        data = self.sudo()
        for xmlid in menus_of(data.menu):
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            # sudo: what the web client also reads for the user.
            window = menu and menu.sudo().action
            is_list = window and window._name == "ir.actions.act_window"
            if is_list and window.res_model == data.model_name:
                return window
        return None

    def _get_window_context(self, window):
        """Its context without what would change the records that are seen."""
        names_known = {
            "uid": self.env.uid,
            "active_id": False,
            "active_ids": [],
            "active_model": False,
            "allowed_company_ids": self.env.companies.ids,
            "context": {},
            "time": time,
        }
        try:
            context = safe_eval((window and window.context) or "{}", names_known)
        except Exception:  # noqa: BLE001 pylint: disable=broad-except
            return {}
        return {
            key: value
            for key, value in dict(context).items()
            if not key.startswith("search_default_")
            and key not in ("group_by", "active_test")
        }
