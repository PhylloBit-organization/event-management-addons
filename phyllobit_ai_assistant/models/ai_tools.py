# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import logging

from odoo import api, models
from odoo.exceptions import AccessError, UserError

from .. import lib
from ..lib.ai.loop import Result
from ..lib.data_query import QueryError

_logger = logging.getLogger(__name__)

MAX_PARTS = 150
MAX_LABEL = 90
MAX_HELP = 180
MAX_OPTIONS = 25
# What the assistant has written in a field or in a line, to go on with it.
MAX_WRITTEN = 400


class PhyllobitAiService(models.AbstractModel):
    """The tools of the AI. All of them run as the user, and none of them writes.

    Another module adds its own ones with a method ``_tool_<name>`` and its definition
    in :mod:`lib.ai.tools`.
    """

    _inherit = "phyllobit.ai.service"

    @api.model
    def _run_tool(self, name, values, screen):
        """Run a tool. A problem is an answer too: the AI reads it and mends it."""
        try:
            with self.env.cr.savepoint():
                return getattr(self, f"_tool_{name}")(values, screen)
        except QueryError as error:
            return Result(str(error), is_error=True)
        except AccessError:
            return Result(
                "The user has no access to that information. Tell them just that.",
                is_error=True,
            )
        except (UserError, ValueError, TypeError, KeyError) as error:
            _logger.info("Assistant: %s(%s): %s", name, values, error)
            return Result(f"That is not right: {error}", is_error=True)
        except Exception:  # pylint: disable=broad-except
            # A field of another module that fails cannot leave the user without answer.
            _logger.exception("Assistant: %s(%s)", name, values)
            return Result("Odoo could not work that out.", is_error=True)

    # ------------------------------------------------------------ guides and places

    @api.model
    def _tool_start_guide(self, values, screen):
        guides = {
            guide["code"] for guide in self.env["phyllobit.ai.guide"]._get_names()
        }
        code = str(values.get("code"))
        if code not in guides:
            return Result(
                f"There is no guide '{code}' in the catalogue.", is_error=True
            )
        mode = "take" if values.get("mode") == "take" else "teach"
        return Result("Started.", act={"kind": "guide", "code": code, "mode": mode})

    @api.model
    def _tool_suggest_guides(self, values, screen):
        guides = {
            guide["code"] for guide in self.env["phyllobit.ai.guide"]._get_names()
        }
        codes = [code for code in values.get("codes") or [] if code in guides][:4]
        if not codes:
            return Result("None of those guides is in the catalogue.", is_error=True)
        return Result("Offered.", act={"kind": "guides", "codes": codes})

    @api.model
    def _tool_navigate(self, values, screen):
        name = str(values.get("menu") or "")
        menus = [
            (xmlid, menu["path"].split(" › "))
            for xmlid, menu in self._get_user_menus().items()
            if menu["action"]
        ]
        found = lib.names.rank_menus(name, menus)
        one = lib.names.only_one(found)
        if one:
            return Result("Opened.", act={"kind": "menu", "xmlid": one[0]})
        if not found:
            return Result(
                f"The user has no menu called '{name}': they may have no access to it.",
                is_error=True,
            )
        options = "; ".join(path for _xmlid, path, _score in found)
        return Result(
            f"Several menus can be that one, call it again with one of: {options}",
            is_error=True,
        )

    # --------------------------------------------------------------------- the screen

    @api.model
    def _get_parts(self, screen):
        """The parts of the screen, cut: they come from the browser."""
        result = []
        for part in (screen.get("parts") or [])[:MAX_PARTS]:
            if isinstance(part, dict) and part.get("ref"):
                rows = part.get("rows") if isinstance(part.get("rows"), list) else []
                result.append(
                    {name: bool(part.get(name)) for name in lib.cards.MARKS}
                    | {
                        "ref": str(part["ref"])[:8],
                        "kind": str(part.get("kind") or ""),
                        "name": str(part.get("name") or ""),
                        "columns": part.get("columns"),
                        "domain": part.get("domain"),
                        "label": str(part.get("label") or "")[:MAX_LABEL],
                        "help": str(part.get("help") or "")[:MAX_HELP],
                        "tab": str(part.get("tab") or "")[:MAX_LABEL],
                        "value": str(part.get("value") or "")[:MAX_WRITTEN],
                        "rows": [
                            str(row)[:MAX_WRITTEN]
                            for row in rows[: lib.forms.MAX_LINES]
                        ],
                    }
                )
        return result

    @api.model
    def _tell_screen(self, screen, with_help=False):
        parts = self._get_parts(screen)
        return lib.cards.screen_as_text(screen, parts, with_help) if parts else ""

    @api.model
    def _tool_get_screen_context(self, values, screen):
        text = self._tell_screen(screen, with_help=True)
        return Result(text or "There is nothing that can be read on the screen.")

    @api.model
    def _tool_calculate(self, values, screen):
        text = str(values.get("expression") or "")
        return Result(f"{text} = {lib.calculator.calculate(text)}")

    @api.model
    def _tool_show_on_screen(self, values, screen):
        refs = {part["ref"] for part in self._get_parts(screen)}
        steps = [
            {"ref": step["ref"], "text": str(step.get("text") or "").strip()[:300]}
            for step in values.get("steps") or []
            if isinstance(step, dict) and step.get("ref") in refs and step.get("text")
        ]
        if not steps:
            return Result(
                "None of those refs is on the screen: use the ones of <screen>.",
                is_error=True,
            )
        steps = steps[: lib.ai.tools.MAX_STEPS]
        return Result("Shown.", act={"kind": "steps", "steps": steps})

    @api.model
    def _tool_explain_field(self, values, screen):
        name = str(values.get("field") or "")
        model = str(screen.get("model") or "")
        if values.get("dataset"):
            model = self._get_data(values).model_name
        if model not in self.env:
            return Result("Which screen or dataset is that field of?", is_error=True)
        infos = self.env[model].fields_get(
            attributes=["string", "help", "type", "selection"]
        )
        options = [(key, info["string"]) for key, info in infos.items()]
        found = lib.names.rank(name, options, 3)
        if name in infos:
            found = [(name, infos[name]["string"], 1.0)]
        if not found:
            return Result(f"There is no field called '{name}' there.", is_error=True)
        lines = []
        for key, label, _score in found:
            info = infos[key]
            lines.append(f"{label} ({info['type']}): {info.get('help') or 'no help'}")
            if info["type"] == "selection":
                labels = [str(option[1]) for option in info["selection"][:MAX_OPTIONS]]
                lines.append(f"  options: {', '.join(labels)}")
        return Result("\n".join(lines))

    @api.model
    def _tool_read_help(self, values, screen):
        question = str(values.get("question") or "")
        manual = str(values.get("manual") or "")
        found = self.env["phyllobit.ai.knowledge"]._look_up(question, manual)
        if not found:
            return Result(
                "The manuals say nothing with those words. Try with others or, if you "
                "answer with what you know, say that it is the usual way in Odoo."
            )
        return Result(
            "\n\n".join(
                f'<article manual="{article["manual"] or ""}" '
                f'title="{article["name"]}">\n{article["body"]}\n</article>'
                for article in found
            )
        )

    # ----------------------------------------------------------------------- the data

    @api.model
    def _get_data(self, values):
        """The data of a question, as the user."""
        code = str(values.get("dataset") or "")
        Data = self.env["phyllobit.ai.data_model"]
        data = Data._by_code(code) if self._is_on("data") else Data
        if not data:
            codes = ", ".join(Data._get_all().mapped("code"))
            raise QueryError(f"There is no dataset '{code}'. There are: {codes}")
        return data.with_env(self.env)

    @api.model
    def _get_data_values(self, values, *names):
        return {
            name: values[name] for name in names if values.get(name) not in (None, "")
        }

    @api.model
    def _show_card(self, card):
        return Result(lib.cards.as_text(card), cards=[card])

    @api.model
    def _tool_count_records(self, values, screen):
        names = ("filters", "period", "date_field", "group_by")
        asked = self._get_data_values(values, *names) | {"operation": "count"}
        return self._show_card(self._get_data(values)._run(asked))

    @api.model
    def _tool_aggregate(self, values, screen):
        names = ("operation", "measure", "filters", "period", "date_field", "group_by")
        asked = self._get_data_values(values, *names)
        return self._show_card(self._get_data(values)._run(asked))

    @api.model
    def _tool_top_records(self, values, screen):
        names = (
            "group_by",
            "measure",
            "order",
            "limit",
            "filters",
            "period",
            "date_field",
        )
        asked = self._get_data_values(values, *names)
        return self._show_card(self._get_data(values)._run_top(asked))

    @api.model
    def _tool_compare_periods(self, values, screen):
        names = (
            "operation",
            "measure",
            "period",
            "compare_with",
            "filters",
            "date_field",
        )
        asked = self._get_data_values(values, *names)
        return self._show_card(self._get_data(values)._run(asked))

    @api.model
    def _tool_search_records(self, values, screen):
        names = ("text", "fields", "filters", "period", "date_field", "limit")
        asked = self._get_data_values(values, *names)
        return self._show_card(self._get_data(values)._run_find(asked))

    @api.model
    def _tool_open_record(self, values, screen):
        data = self._get_data(values)
        text = str(values.get("name") or "").strip()
        found = data._find_named(text)
        one = lib.names.only_one(found)
        if not one:
            return self._ask_which(data, text, found)
        action = data._get_action([], res_id=one[0])
        return Result(f"Opened: {one[1]}", act={"kind": "action", "action": action})

    @api.model
    def _ask_which(self, data, text, found):
        """Several records can be the one that is said: the user has to choose."""
        card = data._get_options(text, found)
        return Result(
            f"{lib.cards.as_text(card)}\nSeveral can be the one. Ask the user which "
            "one it is, without naming them: they are on the card, to press one.",
            cards=[card],
        )

    @api.model
    def _tool_open_view(self, values, screen):
        names = ("filters", "period", "date_field", "group_by")
        data = self._get_data(values)
        view = (
            values.get("view") if values.get("view") in ("pivot", "graph") else "list"
        )
        asked = self._get_data_values(values, *names)
        action = data._get_view_action(asked, view)
        return Result("Opened.", act={"kind": "action", "action": action})
