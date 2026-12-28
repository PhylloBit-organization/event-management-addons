"""The «Bill reader» screen: drop the PDFs, follow the reading and check each
bill beside its PDF. Everything runs as the user; the bills are never posted
from here."""

from importlib.util import find_spec

from odoo import api, models
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools import format_amount, format_date, formatLang

from . import messages

PAGE = 24
BILL_TYPES = ("in_invoice", "in_refund")
TO_REVIEW = ("review", "failed", "error", "not_invoice", "own_invoice")
KINDS = {
    "review": [("state", "=", "draft"), ("ai_reader_state", "in", TO_REVIEW)],
    "verified": [("state", "=", "draft"), ("ai_reader_state", "=", "verified")],
    "queued": [("state", "=", "draft"), ("ai_reader_state", "=", "queued")],
    "posted": [("state", "=", "posted")],
}


class AccountMove(models.Model):
    _inherit = "account.move"

    # ----------------------------------------------------------------- list
    @api.model
    def _ai_reader_desk_domain(self, kind=None):
        base = [
            ("move_type", "in", BILL_TYPES),
            ("ai_reader_state", "!=", False),
            ("company_id", "in", self.env.companies.ids),
        ]
        return base + (KINDS.get(kind) or [("state", "=", "draft")])

    @api.model
    def ai_reader_desk(self, kind=None, search="", offset=0):
        """The figures of the top and one page of bills."""
        domain = self._ai_reader_desk_domain(kind)
        search = (search or "").strip()
        if search:
            domain = expression.AND(
                [
                    domain,
                    [
                        "|",
                        "|",
                        ("ref", "ilike", search),
                        ("name", "ilike", search),
                        ("partner_id", "ilike", search),
                    ],
                ]
            )
        moves = self.search(domain, order="id desc", offset=offset, limit=PAGE)
        return {
            "figures": {
                key: self.search_count(self._ai_reader_desk_domain(key))
                for key in KINDS
            },
            "bills": [move._ai_reader_desk_card() for move in moves],
            "total": self.search_count(domain),
            "problem": self._ai_reader_desk_problem(),
            "can_configure": self.env.user.has_group("base.group_system"),
        }

    @api.model
    def _ai_reader_desk_problem(self):
        """Why nothing can be read now; empty when all is ready."""
        if not find_spec("anthropic"):
            return messages.error_sentence(self.env, "sdk_missing")
        if not self._ai_reader_api_key():
            return messages.error_sentence(self.env, "no_key")
        return ""

    def _ai_reader_desk_tone(self):
        self.ensure_one()
        if self.state == "posted":
            return "posted"
        if self.ai_reader_state in ("verified", "queued"):
            return self.ai_reader_state
        return "error" if self.ai_reader_state in ("error", "failed") else "review"

    def _ai_reader_desk_card(self):
        self.ensure_one()
        states = dict(self._fields["ai_reader_state"]._description_selection(self.env))
        attachment = self.ai_reader_attachment_id
        return {
            "id": self.id,
            "tone": self._ai_reader_desk_tone(),
            "state": self.env._("Confirmed")
            if self.state == "posted"
            else states.get(self.ai_reader_state, ""),
            "supplier": self.partner_id.display_name or "",
            "number": self.ref or "",
            "file": attachment.name or (self.ai_reader_data or {}).get("file") or "",
            "date": format_date(self.env, self.invoice_date) or "",
            "total": format_amount(self.env, self.amount_total, self.currency_id),
            "note": self.ai_reader_note or "",
            "is_refund": self.move_type == "in_refund",
            "company": self.company_id.name if len(self.env.companies) > 1 else "",
        }

    # ------------------------------------------------------------------ bill
    def ai_reader_desk_bill(self):
        """One bill, to check it beside its PDF."""
        self.ensure_one()
        self.check_access("read")
        currency = self.currency_id
        data = self.ai_reader_data or {}
        reading = data.get("reading") or {}
        attachment = self.ai_reader_attachment_id or self._ai_reader_pdf()

        def amount(value):
            return format_amount(self.env, value, currency)

        lines = self.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )
        is_draft = self.state == "draft"
        return {
            **self._ai_reader_desk_card(),
            "vat": self.partner_id.vat or "",
            "due": format_date(self.env, self.invoice_date_due) or "",
            "payment_reference": self.payment_reference or "",
            "iban": self.partner_bank_id.acc_number or "",
            "pdf": attachment.id or False,
            "lines": [
                {
                    "id": line.id,
                    "name": line.name or "",
                    "quantity": formatLang(
                        self.env, line.quantity, dp="Product Unit of Measure"
                    ),
                    "price": formatLang(self.env, line.price_unit, dp="Product Price"),
                    "discount": f"{line.discount:g} %" if line.discount else "",
                    "taxes": ", ".join(line.tax_ids.mapped("name")),
                    "account": line.account_id.display_name or "",
                    "amount": amount(line.price_subtotal),
                }
                for line in lines
            ],
            "taxes": [
                {
                    "label": self._ai_reader_desk_tax_label(row),
                    "base": amount(row.get("base") or 0),
                    "amount": amount(
                        -abs(row["amount"])
                        if row["kind"] == "withholding"
                        else row["amount"]
                    ),
                }
                for row in reading.get("taxes") or []
            ],
            "untaxed": amount(self.amount_untaxed),
            "pdf_total": amount(abs(reading["total"])) if reading.get("total") else "",
            "checks": messages.check_rows(self.env, data.get("checks") or [], currency),
            "line_mode": data.get("line_mode") or "",
            "can_switch": bool(is_draft and lines and data.get("line_mode")),
            "can_read": self.ai_reader_can_read and self.ai_reader_state != "queued",
        }

    @api.model
    def _ai_reader_desk_tax_label(self, row):
        rate = f"{row.get('rate') or 0:g}"
        if row["kind"] == "vat":
            return self.env._("VAT %s %%", rate)
        if row["kind"] == "surcharge":
            return self.env._("Surcharge %s %%", rate)
        if row["kind"] == "withholding":
            return self.env._("Withholding %s %%", rate)
        return self.env._("Tax %s %%", rate)

    # --------------------------------------------------------------- receive
    @api.model
    def ai_reader_desk_receive(self, attachment_ids):
        """A draft bill for each PDF dropped on the screen, read in the
        background. A PDF with an electronic invoice inside needs no reading:
        Odoo has already filled its bill."""
        problem = self._ai_reader_desk_problem()
        if problem:
            raise UserError(problem)
        attachments = self.env["ir.attachment"].search(
            [
                ("id", "in", attachment_ids),
                ("create_uid", "=", self.env.uid),
                ("res_id", "in", (False, 0)),
                ("mimetype", "=", "application/pdf"),
            ],
            order="id",
        )
        if not attachments:
            raise UserError(self.env._("Only PDF files are read."))
        company = self.env.company
        journal = self.env["account.journal"].search(
            [
                *self.env["account.journal"]._check_company_domain(company),
                ("type", "=", "purchase"),
            ],
            limit=1,
        )
        if not journal:
            raise UserError(
                self.env._("%s has no purchase journal: create it first.", company.name)
            )
        moves = journal.with_context(
            default_move_type="in_invoice", ai_reader_queue=True, ai_reader_desk=True
        )._create_document_from_attachment(attachments.ids)
        queued = moves.filtered("ai_reader_state")
        return {"ids": queued.ids, "electronic": len(moves - queued)}

    def ai_reader_desk_read(self):
        """«Read again», now: the lines are only replaced if it is read."""
        self.action_ai_reader_read()
        return self.ai_reader_desk_bill()

    def ai_reader_desk_switch(self, mode):
        self.ensure_one()
        self._ai_reader_switch("summary" if mode == "summary" else "detail")
        return self.ai_reader_desk_bill()

    def action_ai_reader_desk(self):
        """From the bill to the screen where it is checked beside its PDF."""
        self.ensure_one()
        action = self.env["ir.actions.client"]._for_xml_id(
            "ai_bill_reader.action_ai_reader_desk"
        )
        return {**action, "params": {"bill_id": self.id}}
