import base64
import copy
import io
import logging
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, float_round

from .. import lib as reader
from ..lib import checks as reader_checks
from . import messages

_logger = logging.getLogger(__name__)

READER_STATES = [
    ("queued", "Queued"),
    ("verified", "Checked"),
    ("review", "To review"),
    ("failed", "Not read"),
    ("not_invoice", "Not an invoice"),
    ("own_invoice", "Issued by your company"),
    ("error", "Error"),
]
# Minutes to wait before reading again after a temporary error.
RETRY_DELAYS = (2, 10, 30, 120)
# One bill each time the cron runs: the cron saves after each one, so the
# screens show the bills as they are read. It calls again while some remain.
BATCH = 1
LINE_MODES = [("detail", "One line per item"), ("summary", "One line per tax rate")]


class AccountMove(models.Model):
    _inherit = "account.move"

    ai_reader_state = fields.Selection(
        selection=READER_STATES,
        string="AI Reading",
        copy=False,
        index=True,
        readonly=True,
        help="What the AI reader made of the PDF of the bill.",
    )
    ai_reader_data = fields.Json(
        string="AI Reading Data",
        copy=False,
        readonly=True,
        help="What the AI read in the PDF and the checks it passed.",
    )
    ai_reader_attachment_id = fields.Many2one(
        comodel_name="ir.attachment",
        string="PDF Read",
        copy=False,
        readonly=True,
        ondelete="set null",
    )
    ai_reader_note = fields.Char(
        string="AI Reading Note",
        copy=False,
        readonly=True,
        help="Why the bill was not read, or the first problem found.",
    )
    ai_reader_attempts = fields.Integer(copy=False, readonly=True)
    ai_reader_next_try = fields.Datetime(copy=False, readonly=True)
    ai_reader_user_id = fields.Many2one(
        comodel_name="res.users",
        string="Reading Requested By",
        copy=False,
        readonly=True,
    )
    ai_reader_summary = fields.Html(
        string="AI Reading Checks",
        compute="_compute_ai_reader_summary",
        sanitize=False,
    )
    ai_reader_line_mode = fields.Selection(
        selection=LINE_MODES,
        compute="_compute_ai_reader_summary",
    )
    ai_reader_can_read = fields.Boolean(compute="_compute_ai_reader_can_read")

    @api.depends("ai_reader_data", "ai_reader_state", "currency_id")
    def _compute_ai_reader_summary(self):
        for move in self:
            data = move.ai_reader_data or {}
            move.ai_reader_summary = messages.checks_html(
                self.env, data.get("checks") or [], move.currency_id
            )
            move.ai_reader_line_mode = data.get("line_mode") or False

    @api.depends("state", "move_type", "attachment_ids", "ai_reader_state")
    def _compute_ai_reader_can_read(self):
        for move in self:
            move.ai_reader_can_read = bool(
                move.id
                and move.state == "draft"
                and move.move_type in ("in_invoice", "in_refund")
                and move._ai_reader_pdf()
            )

    # ---------------------------------------------------------------- hooks
    def _get_edi_decoder(self, file_data, new=False):
        """A PDF without an embedded e-invoice on a vendor bill is read with
        AI: «Upload», PDF dropped on the list or on the chatter of a draft
        bill, and the email alias of the purchase journal."""
        decoder = super()._get_edi_decoder(file_data, new=new)
        if decoder or file_data.get("type") != "pdf":
            return decoder
        if self.move_type not in ("in_invoice", "in_refund"):
            return decoder
        company = self.company_id or self.env.company
        if not self._ai_reader_api_key():
            return decoder
        if not company.ai_reader_auto and not self.env.context.get("ai_reader_desk"):
            return decoder
        return self._ai_reader_decoder

    def _ai_reader_decoder(self, invoice, file_data, new=False):
        attachment = file_data.get("attachment")
        content = file_data.get("content")
        if content is None and attachment:
            content = attachment.raw
        if not content:
            return False
        context = self.env.context
        if attachment and (context.get("from_alias") or context.get("ai_reader_queue")):
            invoice._ai_reader_enqueue(attachment)
            return True
        return invoice._ai_reader_read(
            content, file_data.get("filename") or "", attachment or False
        )

    def _post(self, soft=True):
        """The line mode used on a bill read with AI becomes the supplier's."""
        posted = super()._post(soft=soft)
        for move in posted.filtered(lambda move: move.ai_reader_data):
            mode = move.ai_reader_data.get("line_mode")
            partner = move.commercial_partner_id
            if mode and partner and partner.ai_reader_line_mode != mode:
                partner.sudo().ai_reader_line_mode = mode
        return posted

    # -------------------------------------------------------------- queue
    def _ai_reader_enqueue(self, attachment=None, delay=0, retry=False):
        user = self.env.user
        requester = user if user._is_internal() and not user._is_superuser() else False
        for move in self:
            move.write(
                {
                    "ai_reader_state": "queued",
                    "ai_reader_attachment_id": (
                        attachment
                        or move.ai_reader_attachment_id
                        or move._ai_reader_pdf()
                    ).id,
                    "ai_reader_next_try": (
                        fields.Datetime.now() + timedelta(minutes=delay)
                        if delay
                        else False
                    ),
                    "ai_reader_user_id": (
                        move.ai_reader_user_id.id
                        if retry
                        else (requester.id if requester else False)
                    ),
                }
            )
            if not retry:
                move.ai_reader_note = False
        cron = self.env.ref(
            "ai_bill_reader.ir_cron_ai_reader", raise_if_not_found=False
        )
        if cron:
            cron.sudo()._trigger(
                fields.Datetime.now() + timedelta(minutes=delay) if delay else None
            )

    @api.model
    def _cron_ai_reader_process(self, limit=BATCH):
        """Read the queued bills, a few at a time (the cron calls again while
        some remain)."""
        domain = [
            ("ai_reader_state", "=", "queued"),
            ("state", "=", "draft"),
            "|",
            ("ai_reader_next_try", "=", False),
            ("ai_reader_next_try", "<=", fields.Datetime.now()),
        ]
        moves = self.search(domain, order="ai_reader_next_try, id", limit=limit)
        remaining = self.search_count(domain) - len(moves)
        done_by_user = {}
        for queued in moves:
            move = queued.with_company(queued.company_id)
            try:
                with self.env.cr.savepoint():
                    move._ai_reader_read_queued()
            except Exception as error:  # noqa: BLE001 - one bill never stops the rest
                _logger.exception("AI reading of bill %s failed", move.id)
                move.write(
                    {
                        "ai_reader_state": "error",
                        "ai_reader_note": messages.error_sentence(
                            self.env, "unexpected", {"detail": str(error)[:200]}
                        ),
                    }
                )
            if move.ai_reader_user_id and move.ai_reader_state != "queued":
                done_by_user.setdefault(move.ai_reader_user_id, self.browse())
                done_by_user[move.ai_reader_user_id] |= move
        for user, user_moves in done_by_user.items():
            user_moves._ai_reader_notify(user, self._ai_reader_pending(user))
        self.env["ir.cron"]._notify_progress(
            done=len(moves), remaining=max(remaining, 0)
        )

    def _ai_reader_read_queued(self):
        self.ensure_one()
        if self.invoice_line_ids:
            self._ai_reader_set_data(
                {"checks": [{"key": "lines_kept", "level": "info", "args": {}}]},
                False,
            )
            return False
        attachment = self.ai_reader_attachment_id or self._ai_reader_pdf()
        if not attachment:
            self.write({"ai_reader_state": False, "ai_reader_note": False})
            return False
        return self._ai_reader_read(attachment.raw, attachment.name, attachment)

    @api.model
    def _ai_reader_pending(self, user):
        """Bills of the user that are still waiting to be read."""
        return self.search_count(
            [
                ("ai_reader_state", "=", "queued"),
                ("ai_reader_user_id", "=", user.id),
                ("ai_reader_next_try", "=", False),
                ("state", "=", "draft"),
            ]
        )

    def _ai_reader_notify(self, user, pending=0):
        """Tell who uploaded the bills that they were read; the screens they
        have open refresh by themselves. While more bills are being read
        there is no message: it comes with the last one."""
        partner = user.partner_id
        partner._bus_send(
            "ai_bill_reader/read", {"move_ids": self.ids, "pending": pending}
        )
        if pending:
            return
        states = dict(self._fields["ai_reader_state"]._description_selection(self.env))
        if len(self) == 1:
            message = self.env._(
                "%(bill)s: %(state)s.",
                bill=self.display_name,
                state=states.get(self.ai_reader_state, ""),
            )
        else:
            counts = Counter(self.mapped("ai_reader_state"))
            message = self.env._(
                "%(count)s bills read with AI: %(detail)s.",
                count=len(self),
                detail=", ".join(
                    f"{counts[key]} {states.get(key, key)}" for key in counts if key
                ),
            )
        partner._bus_send(
            "simple_notification",
            {
                "type": "success"
                if set(self.mapped("ai_reader_state")) <= {"verified"}
                else "warning",
                "title": self.env._("AI Bill Reader"),
                "message": message,
            },
        )

    # -------------------------------------------------------------- reading
    @api.model
    def _ai_reader_api_key(self):
        return (
            self.env["ir.config_parameter"].sudo().get_param("ai_bill_reader.api_key")
            or ""
        ).strip()

    @api.model
    def _ai_reader_engines(self):
        """``(engine, engine for the second reading or None)``."""
        params = self.env["ir.config_parameter"].sudo()
        key = self._ai_reader_api_key()
        model = params.get_param("ai_bill_reader.model") or reader.pricing.DEFAULT_MODEL
        if model not in reader.pricing.MODELS:
            model = reader.pricing.DEFAULT_MODEL
        engine = reader.ClaudeEngine(key, model=model, effort="low")
        # A boolean setting is removed when unticked: no parameter, no second
        # reading (data/ir_config_parameter.xml ticks it on install).
        if not params.get_param("ai_bill_reader.second_pass"):
            return engine, None
        second_model = params.get_param("ai_bill_reader.second_model") or model
        if second_model not in reader.pricing.MODELS:
            second_model = model
        return engine, reader.ClaudeEngine(key, model=second_model, effort="high")

    @api.model
    def _ai_reader_language(self):
        """Language of the notes of the AI, by its name (Spanish / Español)."""
        user = self.ai_reader_user_id or self.env.user
        code = user.lang or self.env.lang
        return self.env["res.lang"].sudo()._lang_get(code).name if code else ""

    def _ai_reader_company_info(self):
        company = self.company_id
        partner = company.partner_id
        vats = {
            company.vat,
            partner.vat,
            company.root_id.vat,
            company.root_id.partner_id.vat,
        }
        vats = tuple(reader.normalize.compact_vat(vat) for vat in vats if vat)
        info = {
            "name": company.name,
            "vat": company.vat or partner.vat or "",
            "country_code": company.country_id.code or "",
            "currency": company.currency_id.name or "",
            "language": self._ai_reader_language(),
        }
        return info, tuple(vat for vat in vats if vat)

    @api.model
    def _ai_reader_pages(self, pdf):
        try:
            from odoo.tools.pdf import PdfFileReader

            return len(PdfFileReader(io.BytesIO(pdf), strict=False).pages)
        except Exception:  # noqa: BLE001 - the API tells if it is unreadable
            return 0

    def _ai_reader_read(self, pdf, filename="", attachment=False):
        """Read the PDF and fill the draft bill. Never raises: what went
        wrong is on the bill (state and note) and in the chatter."""
        self.ensure_one()
        company = self.company_id
        params = self.env["ir.config_parameter"].sudo()
        if not pdf or b"%PDF" not in pdf[:1024]:
            return self._ai_reader_fail("not_pdf", filename)
        if not self._ai_reader_api_key():
            return self._ai_reader_fail("no_key", filename)
        limit = company.ai_reader_monthly_limit
        if limit and company._ai_reader_month_usage()[0] >= limit:
            return self._ai_reader_fail("quota", filename, {"limit": limit})
        pages = self._ai_reader_pages(pdf)
        max_pages = int(params.get_param("ai_bill_reader.max_pages") or 20)
        if max_pages and pages > max_pages:
            return self._ai_reader_fail(
                "pages", filename, {"pages": pages, "limit": max_pages}
            )
        engine, second = self._ai_reader_engines()
        info, vats = self._ai_reader_company_info()
        hints = self.commercial_partner_id.ai_reader_hints or None
        if attachment:
            self.ai_reader_attachment_id = attachment
        try:
            reading, found, calls = reader.read(
                engine, pdf, info, vats, hints=hints, second_engine=second
            )
        except reader.ReaderError as error:
            self._ai_reader_log(
                getattr(error, "calls", []), filename, pages, error.code
            )
            return self._ai_reader_fail(
                error.code, filename, {"detail": error.detail[:200]}, error.retryable
            )
        if reading.get("second_pass") == "kept":
            found = found + [{"key": "second_pass", "level": "info", "args": {}}]
        data = {
            "file": filename,
            "reading": reading,
            "reading_checks": found,
            "checks": found,
            "model": engine.model,
            "calls": len(calls),
            "cost": round(sum(call.cost for call in calls), 6),
        }
        try:
            with self.env.cr.savepoint():
                self._ai_reader_apply(data)
        except Exception as error:  # noqa: BLE001 - the reading is charged: keep it
            _logger.exception("The AI reading could not be written on bill %s", self.id)
            self._ai_reader_log(calls, filename, pages, "error")
            return self._ai_reader_fail(
                "unexpected", filename, {"detail": str(error)[:200]}
            )
        self._ai_reader_log(calls, filename, pages, self.ai_reader_state)
        return True

    def _ai_reader_fail(self, code, filename="", args=None, retryable=False):
        """Mark the bill as not read. A temporary error goes back to the
        queue a few times before giving up."""
        note = messages.error_sentence(self.env, code, args)
        if retryable and self.ai_reader_attempts < len(RETRY_DELAYS):
            delay = RETRY_DELAYS[self.ai_reader_attempts]
            self.ai_reader_attempts += 1
            self._ai_reader_enqueue(delay=delay, retry=True)
            self.ai_reader_note = note
            return False
        self.write(
            {
                "ai_reader_state": "error",
                "ai_reader_note": note,
                "ai_reader_attempts": 0,
                "ai_reader_next_try": False,
            }
        )
        self.message_post(
            body=self.env._(
                "The AI could not read «%(file)s»: %(reason)s",
                file=filename,
                reason=note,
            )
        )
        return False

    def _ai_reader_log(self, calls, filename, pages, result):
        Usage = self.env["ai.bill.reader.usage"].sudo()
        for number, call in enumerate(calls, start=1):
            Usage.create(
                {
                    "move_id": self.id,
                    "company_id": self.company_id.id,
                    "user_id": (self.ai_reader_user_id or self.env.user).id,
                    "file_name": filename,
                    "pages": pages,
                    "pass_number": number,
                    "model": call.model,
                    "input_tokens": call.input_tokens,
                    "output_tokens": call.output_tokens,
                    "cache_write_tokens": call.cache_write,
                    "cache_read_tokens": call.cache_read,
                    "cost": call.cost,
                    "seconds": call.seconds,
                    "request_id": call.request_id,
                    "result": result or "",
                }
            )

    # -------------------------------------------------------------- writing
    def _ai_reader_set_data(self, data, state, note=None):
        self.write(
            {
                "ai_reader_data": data,
                "ai_reader_state": state,
                "ai_reader_note": note or False,
                "ai_reader_attempts": 0,
                "ai_reader_next_try": False,
            }
        )

    def _ai_reader_apply(self, data, mode=None, post=True):
        """Write a reading on the draft bill: supplier, number, dates, currency,
        bank account and lines (the ones it had are replaced)."""
        self.ensure_one()
        if self.state != "draft":
            raise UserError(self.env._("Only draft bills are filled from the PDF."))
        data = copy.deepcopy(data)
        reading = data["reading"]
        # The checks of the reading itself; the ones of the bill are made
        # again on every apply.
        found = list(data.get("reading_checks") or [])
        state = reader_checks.state(reading, found)
        if state in ("not_invoice", "own_invoice", "failed"):
            data["checks"] = found
            self._ai_reader_set_data(data, state, self._ai_reader_first_note(found))
            if post:
                self._ai_reader_post_message(data)
            return
        partner, partner_checks = self._ai_reader_partner(reading["supplier"])
        found += partner_checks
        mode = (
            mode or partner.ai_reader_line_mode or self.company_id.ai_reader_line_mode
        )
        keys = {item["key"] for item in found}
        if mode == "detail" and (keys & {"lines_sum", "lines"}) and reading["taxes"]:
            mode = "summary"
            found.append({"key": "summary", "level": "info", "args": {}})
        data["line_mode"] = mode or "detail"
        vals = {}
        refund = reading["document_type"] == "credit_note"
        if refund and self.move_type == "in_invoice":
            vals["move_type"] = "in_refund"
        elif not refund and self.move_type == "in_refund":
            vals["move_type"] = "in_invoice"
        if partner:
            vals["partner_id"] = partner.id
        if reading["number"]:
            vals["ref"] = reading["number"]
        if reading["date"]:
            vals["invoice_date"] = reading["date"]
        if reading["payment_reference"]:
            vals["payment_reference"] = reading["payment_reference"]
        if reading["order_reference"] and not self.invoice_origin:
            vals["invoice_origin"] = reading["order_reference"]
        currency, currency_checks = self._ai_reader_currency(reading["currency"])
        found += currency_checks
        if currency:
            vals["currency_id"] = currency.id
        line_vals, line_checks = self._ai_reader_line_vals(
            reading, data["line_mode"], partner
        )
        found += line_checks
        vals["invoice_line_ids"] = [
            Command.delete(line.id) for line in self.invoice_line_ids
        ] + [Command.create(line) for line in line_vals]
        with self._get_edi_creation() as move:
            move.write(vals)
            if (
                reading["due_date"]
                and not move.invoice_payment_term_id
                and reading["due_date"] >= (reading["date"] or reading["due_date"])
            ):
                move.invoice_date_due = reading["due_date"]
        found += self._ai_reader_bank(reading["supplier"].get("iban"))
        found += self._ai_reader_refund_origin(reading)
        found += self._ai_reader_adjust_tax(reading)
        total = reading["total"]
        if total and float_compare(
            abs(total), self.amount_total, precision_rounding=self.currency_id.rounding
        ):
            found.append(
                {
                    "key": "odoo_total",
                    "level": "error",
                    "args": {"odoo": self.amount_total, "pdf": abs(total)},
                }
            )
        if self.duplicated_ref_ids:
            found.append({"key": "duplicate", "level": "warning", "args": {}})
        data["checks"] = found
        state = reader_checks.state(reading, found)
        self._ai_reader_set_data(data, state, self._ai_reader_first_note(found))
        if post:
            self._ai_reader_post_message(data)

    def _ai_reader_first_note(self, found):
        for level in ("error", "warning"):
            for item in found:
                if item["level"] == level:
                    return messages.check_sentence(self.env, item, self.currency_id)
        return False

    def _ai_reader_post_message(self, data):
        states = dict(self._fields["ai_reader_state"]._description_selection(self.env))
        lines = len(
            self.invoice_line_ids.filtered(lambda line: line.display_type == "product")
        )
        body = self.env._(
            "Read with AI from «%(file)s»: %(state)s, %(lines)s line(s).",
            file=data.get("file") or "",
            state=states.get(self.ai_reader_state, ""),
            lines=lines,
        )
        created = [item for item in data["checks"] if item["key"] == "partner_created"]
        if created:
            body = Markup("%s<br/>%s") % (
                body,
                messages.check_sentence(self.env, created[0], self.currency_id),
            )
        self.message_post(body=body)

    # -------------------------------------------------------------- supplier
    def _ai_reader_partner(self, supplier):
        """``(partner, checks)``: by tax id, bank account, email, phone or
        name; else a new contact (if the company allows it)."""
        Partner = self.env["res.partner"].with_company(self.company_id)
        name, vat = supplier.get("name"), supplier.get("vat")
        partner = Partner._retrieve_partner(
            name=name,
            phone=supplier.get("phone"),
            email=supplier.get("email"),
            vat=vat,
            company=self.company_id,
        )
        own = self.company_id.partner_id | self.company_id.root_id.partner_id
        if partner.commercial_partner_id in own:
            partner = Partner
        if not partner and supplier.get("iban"):
            bank = self.env["res.partner.bank"].search(
                [
                    ("sanitized_acc_number", "=", supplier["iban"]),
                    ("partner_id", "not in", own.ids),
                    *self.env["res.partner.bank"]._check_company_domain(
                        self.company_id
                    ),
                ],
                limit=1,
            )
            partner = bank.partner_id
        if partner:
            return partner.commercial_partner_id, []
        if not name:
            return Partner, []
        if not self.company_id.ai_reader_create_partner:
            return Partner, [
                {"key": "partner_missing", "level": "warning", "args": {"name": name}}
            ]
        return self._ai_reader_create_partner(supplier)

    def _ai_reader_create_partner(self, supplier):
        country = self.env["res.country"]
        if supplier.get("country_code"):
            country = country.search([("code", "=", supplier["country_code"])], limit=1)
        state = self.env["res.country.state"]
        if country and supplier.get("state"):
            state = state.search(
                [
                    ("country_id", "=", country.id),
                    ("name", "=ilike", supplier["state"]),
                ],
                limit=1,
            )
        vals = {
            "name": supplier["name"],
            "is_company": True,
            "street": supplier.get("street"),
            "zip": supplier.get("zip"),
            "city": supplier.get("city"),
            "state_id": state.id or False,
            "country_id": country.id or False,
            "email": supplier.get("email"),
            "phone": supplier.get("phone"),
            "website": supplier.get("website"),
            "vat": supplier.get("vat"),
        }
        Partner = self.env["res.partner"].with_company(self.company_id)
        found = [
            {
                "key": "partner_created",
                "level": "info",
                "args": {"name": supplier["name"]},
            }
        ]
        try:
            with self.env.cr.savepoint():
                return Partner.create(vals), found
        except ValidationError:
            _logger.info(
                "New supplier without its tax id %s", vals["vat"], exc_info=True
            )
        vat = vals.pop("vat")
        found.append({"key": "vat_rejected", "level": "warning", "args": {"vat": vat}})
        return Partner.create(vals), found

    def _ai_reader_bank(self, iban):
        """The supplier's bank account of the invoice. A new account is added
        (never trusted for payments); an IBAN that differs from the known ones
        is only reported: it is the usual trick of invoice fraud."""
        partner = self.commercial_partner_id
        if not iban or not partner:
            return []
        Bank = self.env["res.partner.bank"]
        accounts = Bank.search(
            [
                ("partner_id", "child_of", partner.id),
                *Bank._check_company_domain(self.company_id),
            ]
        )
        same = accounts.filtered(lambda bank: bank.sanitized_acc_number == iban)
        if same:
            self.partner_bank_id = same[:1]
            return []
        if accounts:
            return [{"key": "bank_other", "level": "warning", "args": {"iban": iban}}]
        try:
            with self.env.cr.savepoint():
                bank = Bank.create({"partner_id": partner.id, "acc_number": iban})
        except (ValidationError, UserError):
            _logger.info("Bank account %s not created", iban, exc_info=True)
            return []
        self.partner_bank_id = bank
        # Not trusted for payments until someone checks it (native flag).
        return [{"key": "bank_new", "level": "info", "args": {"iban": iban}}]

    def _ai_reader_currency(self, code):
        if not code or code == self.company_id.currency_id.name:
            return self.company_id.currency_id, []
        currency = (
            self.env["res.currency"]
            .with_context(active_test=False)
            .search([("name", "=", code)], limit=1)
        )
        if not currency:
            return False, [
                {
                    "key": "currency_unknown",
                    "level": "warning",
                    "args": {"currency": code},
                }
            ]
        if not currency.active:
            return False, [
                {
                    "key": "currency_inactive",
                    "level": "error",
                    "args": {"currency": code},
                }
            ]
        return currency, []

    def _ai_reader_refund_origin(self, reading):
        number = reading.get("refunded_number")
        if self.move_type != "in_refund" or not number or not self.partner_id:
            return []
        origin = self.search(
            [
                ("move_type", "=", "in_invoice"),
                ("state", "=", "posted"),
                ("commercial_partner_id", "=", self.commercial_partner_id.id),
                ("ref", "=", number),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        )
        if not origin:
            return []
        self.reversed_entry_id = origin
        return [{"key": "refund_of", "level": "info", "args": {"name": origin.name}}]

    # ----------------------------------------------------------------- taxes
    @api.model
    def _ai_reader_plain_tax(self, tax):
        """A tax charged on the bill, not a self-assessed one (+100 % and
        -100 %, as reverse charge)."""
        lines = tax.invoice_repartition_line_ids.filtered(
            lambda line: line.repartition_type == "tax"
        )
        return float_compare(sum(lines.mapped("factor_percent")), 100, 2) == 0

    def _ai_reader_tax(
        self, rate, partner, kind="vat", price_include=False, reverse_charge=False
    ):
        """The purchase tax of the company for a rate of the invoice: the one
        last used with the supplier, the default purchase tax, or the first.
        A rate 0 with reverse charge is the default purchase tax mapped by the
        fiscal position of the supplier (intra-community purchases)."""
        company = self.company_id
        Tax = self.env["account.tax"].with_company(company)
        if reverse_charge and not rate:
            position = (
                self.env["account.fiscal.position"]
                .with_company(company)
                ._get_fiscal_position(partner)
                if partner
                else False
            )
            default = company.account_purchase_tax_id
            if position and default:
                mapped = position.map_tax(default)
                if mapped and mapped != default:
                    return mapped
        amount = -rate if kind == "withholding" else rate
        taxes = Tax.search(
            [
                *Tax._check_company_domain(company),
                ("type_tax_use", "=", "purchase"),
                ("amount_type", "=", "percent"),
                ("amount", "=", float(amount)),
            ]
        ).filtered(
            lambda tax: (
                bool(tax.price_include) == bool(price_include)
                and self._ai_reader_plain_tax(tax)
            )
        )
        if not taxes:
            return Tax
        if partner:
            used = self.env["account.move.line"].search(
                [
                    ("partner_id", "=", partner.id),
                    ("move_id.move_type", "in", ("in_invoice", "in_refund")),
                    ("parent_state", "=", "posted"),
                    ("tax_ids", "in", taxes.ids),
                    ("company_id", "=", company.id),
                ],
                order="id desc",
                limit=1,
            )
            for tax in used.tax_ids:
                if tax in taxes:
                    return tax
        default = company.account_purchase_tax_id
        if default in taxes:
            return default
        return taxes.sorted("sequence")[:1]

    def _ai_reader_partner_account(self, partner):
        """The expense account most used on the supplier's last bills."""
        if not partner:
            return self.env["account.account"]
        lines = self.env["account.move.line"].search(
            [
                ("partner_id", "=", partner.id),
                ("move_id.move_type", "in", ("in_invoice", "in_refund")),
                ("parent_state", "=", "posted"),
                ("display_type", "=", "product"),
                ("company_id", "=", self.company_id.id),
            ],
            order="id desc",
            limit=40,
        )
        counts = Counter(line.account_id for line in lines if line.account_id)
        return counts.most_common(1)[0][0] if counts else self.env["account.account"]

    def _ai_reader_product(self, code, partner):
        """The product of a supplier's code: its vendor price list, then the
        internal reference or the barcode (only if one product has it)."""
        Product = self.env["product.product"]
        if not code:
            return Product
        if partner:
            info = self.env["product.supplierinfo"].search(
                [
                    ("partner_id", "=", partner.id),
                    ("product_code", "=", code),
                    *self.env["product.supplierinfo"]._check_company_domain(
                        self.company_id
                    ),
                ],
                limit=1,
            )
            if info:
                return info.product_id or info.product_tmpl_id.product_variant_id
        products = Product.search(
            [
                "|",
                ("default_code", "=", code),
                ("barcode", "=", code),
                *Product._check_company_domain(self.company_id),
            ],
            limit=2,
        )
        return products if len(products) == 1 else Product

    def _ai_reader_line_vals(self, reading, mode, partner):
        """``(values of the lines, checks)``: one line per item, or one per
        tax rate."""
        found = []
        include = reading["prices_include_tax"]
        reverse = reading["reverse_charge"]
        cache = {}

        def tax(rate, kind="vat"):
            key = (rate, kind)
            if key not in cache:
                cache[key] = self._ai_reader_tax(
                    rate,
                    partner,
                    kind=kind,
                    price_include=include,
                    reverse_charge=reverse,
                )
                if not cache[key] and (rate or reverse):
                    found.append(
                        {
                            "key": "tax_missing",
                            "level": "warning",
                            "args": {"rate": rate},
                        }
                    )
            return cache[key]

        withholdings = [t for t in reading["taxes"] if t["kind"] == "withholding"]
        withholding_tax = self.env["account.tax"]
        for row in withholdings:
            withholding_tax |= tax(row["rate"], "withholding")
        flagged = any(line["withholding"] for line in reading["lines"])
        account = self._ai_reader_partner_account(partner)
        lines = []
        if mode == "detail" and reading["lines"]:
            digits = self.env["decimal.precision"].precision_get("Product Price")
            single = [t["rate"] for t in reading["taxes"] if t["kind"] == "vat"]
            for line in reading["lines"]:
                vals = self._ai_reader_detail_line(line, digits)
                rates = line["tax_rates"] or (single[:1] if len(single) == 1 else [])
                taxes = self.env["account.tax"]
                for rate in rates:
                    taxes |= tax(rate)
                if withholdings and (line["withholding"] or not flagged):
                    taxes |= withholding_tax
                vals["tax_ids"] = [Command.set(taxes.ids)]
                product = self._ai_reader_product(line["code"], partner)
                if product:
                    vals["product_id"] = product.id
                elif account:
                    vals["account_id"] = account.id
                lines.append(vals)
            return lines, found
        number = reading["number"] or ""
        count = len(reading["lines"])
        vat_rows = [t for t in reading["taxes"] if t["kind"] in ("vat", "other")]
        surcharges = [t for t in reading["taxes"] if t["kind"] == "surcharge"]
        if not vat_rows:
            vat_rows = [{"rate": 0.0, "base": reading["untaxed"], "kind": "vat"}]
        for row in vat_rows:
            taxes = (
                tax(row["rate"])
                if (row["rate"] or reverse)
                else self.env["account.tax"]
            )
            for surcharge in surcharges:
                if abs(surcharge["base"] - row["base"]) <= 0.01:
                    taxes |= tax(surcharge["rate"])
            taxes |= withholding_tax
            name = (
                self.env._(
                    "Invoice %(number)s: %(count)s items", number=number, count=count
                )
                if count
                else self.env._("Invoice %s", number)
            )
            if len(vat_rows) > 1:
                name = f"{name} ({row['rate']:g} %)"
            vals = {
                "name": name,
                "quantity": 1,
                "price_unit": row["base"],
                "tax_ids": [Command.set(taxes.ids)],
            }
            if account:
                vals["account_id"] = account.id
            lines.append(vals)
        return lines, found

    @api.model
    def _ai_reader_detail_line(self, line, digits):
        """Values of one item. A unit price with more decimals than the
        database keeps (0.0066 a screw) would change the amount: then the
        line is 1 × the amount and its name says the quantity and price."""
        quantity = Decimal(str(line["quantity"]))
        price = Decimal(str(line["price"]))
        discount = Decimal(str(line["discount"]))
        amount = Decimal(str(line["amount"]))
        name = line["description"] or ""
        if line["code"]:
            name = f"[{line['code']}] {name}"
        rounded = Decimal(str(float_round(float(price), precision_digits=digits)))
        subtotal = (quantity * rounded * (1 - discount / 100)).quantize(Decimal("0.01"))
        if subtotal != amount.quantize(Decimal("0.01")):
            unit = f" {line['unit']}" if line["unit"] else ""
            off = f" -{discount:g} %" if discount else ""
            return {
                "name": f"{name} ({quantity:g}{unit} × {price:g}{off})",
                "quantity": 1,
                "price_unit": float(amount),
            }
        return {
            "name": name,
            "quantity": float(quantity),
            "price_unit": float(price),
            "discount": float(discount),
        }

    def _ai_reader_adjust_tax(self, reading):
        """The tax of the invoice when Odoo's differs only by rounding, as
        the manual change of the tax that Odoo allows on vendor bills."""
        if reading["prices_include_tax"]:
            return []
        groups = {}
        for line in self.invoice_line_ids:
            for line_tax in line.tax_ids:
                if line_tax.amount > 0:
                    groups.setdefault(line_tax.amount, line_tax.tax_group_id.id)
        pdf_amounts = {}
        for row in reading["taxes"]:
            if row["kind"] == "withholding" or not row["rate"]:
                continue
            group = groups.get(row["rate"])
            if not group:
                return []
            pdf_amounts[group] = pdf_amounts.get(group, 0) + abs(row["amount"])
        if not pdf_amounts:
            return []
        totals = copy.deepcopy(self.tax_totals or {})
        computed = {}
        for subtotal in totals.get("subtotals") or []:
            for group in subtotal.get("tax_groups") or []:
                computed[group["id"]] = (
                    computed.get(group["id"], 0) + group["tax_amount_currency"]
                )
        lines = len(
            self.invoice_line_ids.filtered(lambda line: line.display_type == "product")
        )
        changes = reader.rounding.adjustments(pdf_amounts, computed, lines)
        if not changes:
            return []
        before = self.amount_tax
        for subtotal in totals["subtotals"]:
            for group in subtotal["tax_groups"]:
                if group["id"] in changes:
                    group["tax_amount_currency"] = float(changes[group["id"]])
        self.tax_totals = totals
        return [
            {
                "key": "vat_adjusted",
                "level": "info",
                "args": {"amount": round(self.amount_tax - before, 2)},
            }
        ]

    # --------------------------------------------------------------- actions
    def _ai_reader_pdf(self):
        """The PDF of the bill: the main attachment, or the last PDF."""
        self.ensure_one()
        main = self.message_main_attachment_id
        if main and main.mimetype == "application/pdf":
            return main
        return self.env["ir.attachment"].search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("mimetype", "=", "application/pdf"),
            ],
            order="id desc",
            limit=1,
        )

    def _ai_reader_check_readable(self):
        for move in self:
            if move.state != "draft" or move.move_type not in (
                "in_invoice",
                "in_refund",
            ):
                raise UserError(self.env._("Only draft vendor bills are read with AI."))
            if not move._ai_reader_pdf():
                raise UserError(
                    self.env._(
                        "Attach the PDF of the invoice to %s first.", move.display_name
                    )
                )

    def action_ai_reader_read(self):
        """Read (again) the PDF of the draft bill now."""
        self.ensure_one()
        self._ai_reader_check_readable()
        attachment = self._ai_reader_pdf()
        self.ai_reader_attempts = 0
        self._ai_reader_read(
            attachment.raw or base64.b64decode(attachment.datas or b""),
            attachment.name,
            attachment,
        )
        return True

    def action_ai_reader_queue(self):
        """«Read with AI» on the selected bills: in the background."""
        moves = self.filtered(
            lambda move: (
                move.state == "draft"
                and move.move_type in ("in_invoice", "in_refund")
                and move._ai_reader_pdf()
            )
        )
        moves.write({"ai_reader_attempts": 0})
        moves._ai_reader_enqueue()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "info",
                "message": self.env._(
                    "%(count)s bill(s) queued: you will be notified when they are "
                    "read. Skipped (not draft or without PDF): %(skipped)s.",
                    count=len(moves),
                    skipped=len(self - moves),
                ),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def _ai_reader_switch(self, mode):
        self.ensure_one()
        data = self.ai_reader_data
        if self.state != "draft" or not data or not data.get("reading"):
            return False
        self._ai_reader_apply(data, mode=mode, post=False)
        return True

    def action_ai_reader_detail(self):
        return self._ai_reader_switch("detail")

    def action_ai_reader_summary(self):
        return self._ai_reader_switch("summary")
