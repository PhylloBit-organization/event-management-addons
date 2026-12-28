# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import math
import zlib
from collections import Counter

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import file_open

from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG

from ..lib import articles

# Articles that are read to find the ones that answer: the ones with more of the words.
MAX_READ = 120
# The words of a question that are looked for: the rest says no more.
MAX_WORDS = 14
# The index of all the manuals, which goes in every question.
MAX_INDEX = 14000


class PhyllobitAiKnowledge(models.Model):
    """What the assistant has read: the manuals and the rules of the company."""

    _name = "phyllobit.ai.knowledge"
    _description = "Article for the Assistant"
    _order = "manual, sequence, id"

    name = fields.Char(string="Title", required=True)
    manual = fields.Char(
        index=True, help="The manual it comes from. It is named in the answer."
    )
    file_name = fields.Char(
        readonly=True,
        copy=False,
        index=True,
        help="Import the same file again to update it.",
    )
    body = fields.Text(string="Text", required=True, help="In Markdown.")
    keywords = fields.Char(
        help="Other words that users say for this, separated by commas."
    )
    sequence = fields.Integer(default=100)
    active = fields.Boolean(default=True)
    is_always = fields.Boolean(
        string="In Every Question",
        help="For what the AI must always know: what the company calls things, a rule… "
        "It is read with every question, so keep it short.",
    )
    group_ids = fields.Many2many(
        "res.groups",
        string="Groups",
        help="Only for users in any of these groups. Empty: for everybody.",
    )
    required_module = fields.Char(
        readonly=True, help="It is read only while this module is installed."
    )
    package = fields.Char(
        readonly=True, copy=False, help="Module and file where it comes from."
    )
    customized = fields.Boolean(
        readonly=True,
        copy=False,
        help="Changed here: updates of its module leave it as it is.",
    )

    def write(self, vals):
        result = super().write(vals)
        if {"name", "body", "manual"} & set(vals):
            self._mark_customized()
        return result

    @api.model
    def _get_allowed_domain(self):
        groups = self.env.user.sudo().groups_id.ids
        installed = self.env["ir.module.module"]._installed()
        return [
            ("required_module", "in", [False, *installed]),
            "|",
            ("group_ids", "=", False),
            ("group_ids", "in", groups),
        ]

    @api.model
    def _get_always(self):
        """The short articles that go in every question."""
        domain = [("is_always", "=", True), *self._get_allowed_domain()]
        return [f"{article.name}\n{article.body}" for article in self.search(domain)]

    @api.model
    def _get_index(self):
        """The manuals that this user can read, with the names of their main parts."""
        manuals = {}
        for article in self.search_read(self._get_allowed_domain(), ["name", "manual"]):
            part = article["name"].partition(" › ")[0]
            manuals.setdefault(article["manual"] or "", {}).setdefault(part)
        lines = [f"- {name}: {' · '.join(parts)}" for name, parts in manuals.items()]
        return "\n".join(lines)[:MAX_INDEX]

    @api.model
    def _look_up(self, question, manual="", limit=6):
        """The articles that answer a question, the best ones first.

        :param manual: look first in the one with this title
        """
        allowed = self._get_allowed_domain()
        titles = self._get_titles(manual)
        inside = [*allowed, ("manual", "in", titles)] if titles else []
        return (inside and self._search_in(inside, question, limit)) or self._search_in(
            allowed, question, limit
        )

    @api.model
    def _get_titles(self, title):
        """The titles of the articles that are of the same manual."""
        wanted = articles.key(title)
        everything = self.with_context(active_test=False)
        found = everything._read_group([("manual", "!=", False)], ["manual"])
        return [name for (name,) in found if wanted and articles.key(name) == wanted]

    @api.model
    def _search_in(self, allowed, question, limit):
        words = [word for word in articles.words(question) if len(word) > 2]
        total = self.search_count(allowed)
        points = Counter()
        seen = {}
        for word in list(dict.fromkeys(words))[:MAX_WORDS]:
            pattern = articles.pattern(word)
            titles = ["|", ("name", "ilike", pattern), ("keywords", "ilike", pattern)]
            in_title = self.search([*allowed, *titles])
            in_body = self.search([*allowed, ("body", "ilike", pattern)])
            seen[word] = len(in_title | in_body)
            for found, weight in ((in_title, 2), (in_body, 1)):
                # A word that is everywhere says little of what is asked.
                rare = math.log(1 + total / (len(found) or 1))
                points.update(dict.fromkeys(found.ids, weight * rare))
        best = self.browse([key for key, _points in points.most_common(MAX_READ)])
        found = best.read(["name", "manual", "keywords", "body"])
        return articles.search(found, question, limit, seen, total)

    @api.model
    def _import_markdown(self, file_name, text):
        """The articles of a manual, in the place of the ones that it had.

        :return: ``(title, number of articles)``
        """
        name = file_name.rpartition(".")[0] or file_name
        title, parts = articles.split(text, name.replace("_", " "))
        # Also the ones of the same manual in another file, or brought by a module: what
        # the company imports goes first.
        old = self.with_context(active_test=False).search(
            [
                "|",
                ("file_name", "=", file_name),
                "&",
                ("manual", "in", self._get_titles(title)),
                "|",
                ("file_name", "!=", False),
                ("package", "!=", False),
            ]
        )
        # What was chosen by hand for an article stays in the new one.
        kept = {
            article.name: {
                "keywords": article.keywords,
                "active": article.active,
                "is_always": article.is_always,
                "group_ids": [fields.Command.set(article.group_ids.ids)],
            }
            for article in old
        }
        old.unlink()
        self.create(
            [
                {
                    **kept.get(part["name"], {}),
                    "name": part["name"],
                    "body": part["body"],
                    "manual": title,
                    "file_name": file_name,
                    "sequence": 10 * (index + 1),
                }
                for index, part in enumerate(parts)
            ]
        )
        return title, len(parts)

    # ---------------------------------------------------------- manuals of a module

    @api.model
    def _load_manual_files(self, module, manuals, always=()):
        """Load the manuals of a module (``data/knowledge/<name>.md``).

        Called from an XML data file, in the installation and in every update. Each
        article gets its own XML ID, so Odoo takes away the ones that a new version
        drops, and all of them when the module is uninstalled.

        :param dict manuals: the name of each file, with the module that has to be
            installed to read it, or nothing
        :param always: the files that go in every question
        """
        for name, needs in manuals.items():
            self._load_manual(module, name, needs, is_always=name in always)

    @api.model
    def _load_manual(self, module, name, needs="", is_always=False):
        """The articles of a manual, but the ones that have been changed by hand."""
        path = f"{module}/data/knowledge/{name}.md"
        with file_open(path, filter_ext=(".md",)) as file:
            title, parts = articles.split(file.read(), name)
        imported = [
            ("manual", "in", self._get_titles(title)),
            ("file_name", "!=", False),
        ]
        if self.with_context(active_test=False).search_count(imported, limit=1):
            # The company has imported its own version of this manual.
            return self.browse()
        times = Counter()
        data = []
        for index, part in enumerate(parts):
            label = part["name"]
            times[label] += 1
            code = f"{zlib.crc32(label.encode()):08x}_{times[label]}"
            xmlid = f"{module}.knowledge_{name.lower()}_{code}"
            existing = self.env.ref(xmlid, raise_if_not_found=False)
            if existing and existing.customized:
                continue
            values = {
                "name": label,
                "body": part["body"],
                "manual": title,
                "sequence": 10 * (index + 1),
                "required_module": needs,
                "package": f"{module}/{name}",
            }
            if not existing and is_always:
                values["is_always"] = True
            data.append({"xml_id": xmlid, "values": values})
        return self._load_records(data)

    def _get_package_data(self):
        """Their external identifiers."""
        # sudo: only the administrators of Odoo can read them.
        return (
            self.env["ir.model.data"]
            .sudo()
            .search([("model", "=", self._name), ("res_id", "in", self.ids)])
        )

    def _mark_customized(self):
        context = self.env.context
        if context.get("install_mode") or context.get(MODULE_UNINSTALL_FLAG):
            return
        changed = self.filtered(
            lambda article: article.package and not article.customized
        )
        if changed:
            # Without this, the update would delete what its module does not load.
            changed._get_package_data().noupdate = True
            changed.customized = True

    def action_restore(self):
        """Forget what was changed by hand: the article as its module brings it."""
        self.ensure_one()
        if not (self.package and self.customized):
            return
        self._get_package_data().noupdate = False
        self.customized = False
        module, name = self.package.split("/")
        if self not in self._load_manual(module, name, self.required_module):
            raise UserError(
                self.env._("Its module no longer includes it: make a copy of it.")
            )
