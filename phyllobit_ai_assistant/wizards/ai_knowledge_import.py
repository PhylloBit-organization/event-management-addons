# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo import fields, models
from odoo.exceptions import UserError

from ..lib import word_file

WORD = ".docx"
EXTENSIONS = (WORD, ".md", ".markdown", ".txt")


class PhyllobitAiKnowledgeImport(models.TransientModel):
    """Bring the manuals of the company: each section becomes an article."""

    _name = "phyllobit.ai.knowledge.import"
    _description = "Import Manuals for the Assistant"

    attachment_ids = fields.Many2many(
        "ir.attachment",
        string="Choose the Files",
        help="Word (.docx), Markdown (.md) or text files.",
    )

    def action_import(self):
        self.ensure_one()
        if not self.attachment_ids:
            raise UserError(self.env._("Choose at least one file."))
        wrong = [
            file.name
            for file in self.attachment_ids
            if not (file.name or "").lower().endswith(EXTENSIONS)
        ]
        if wrong:
            raise UserError(
                self.env._(
                    "These files are not Word (.docx), Markdown nor text: %s",
                    ", ".join(wrong),
                )
            )
        Knowledge = self.env["phyllobit.ai.knowledge"]
        total = 0
        for file in self.attachment_ids:
            total += Knowledge._import_markdown(file.name, self._get_text(file))[1]
        count = len(self.attachment_ids)
        self.attachment_ids.unlink()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._(
                    "Read: %(articles)s articles of %(files)s files.",
                    articles=total,
                    files=count,
                ),
                # The list below is read again.
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def _get_text(self, file):
        """The text of a file, in Markdown."""
        data = file.raw or b""
        if file.name.lower().endswith(WORD):
            try:
                return word_file.to_markdown(data)
            except ValueError as error:
                raise UserError(
                    self.env._(
                        "«%s» is not a Word document that can be read.", file.name
                    )
                ) from error
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise UserError(
                self.env._("«%s» is not a UTF-8 text file.", file.name)
            ) from error
