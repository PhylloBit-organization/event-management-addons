from odoo import models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    def _create_document_from_attachment(self, attachment_ids):
        """Several PDFs uploaded at once are read in the background: one
        request must not wait for all of them (nor hit the time limit). A
        single PDF is read at once, so its bill opens filled."""
        attachments = self.env["ir.attachment"].browse(attachment_ids)
        if len(attachments) > 1:
            self = self.with_context(ai_reader_queue=True)  # noqa: PLW0642
        return super()._create_document_from_attachment(attachment_ids)
