# Copyright 2025 Creyox Technologies
# Copyright 2026 Guiovany Abril (rewrite and fixes)
# License OPL-1 (see LICENSE file).
import logging
from datetime import datetime, time, timedelta
from urllib.parse import urlencode

import pytz
from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tools import format_amount, format_date

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment_stripe.const import CURRENCY_DECIMALS

from . import stripe_tools

_logger = logging.getLogger(__name__)

INTERVAL_SELECTION = [
    ("day", "Días"),
    ("week", "Semanas"),
    ("month", "Meses"),
    ("year", "Años"),
]
# Stripe accepts billing periods of one year at most.
MAX_INTERVAL_COUNT = {"day": 365, "week": 52, "month": 12, "year": 1}
# Local hour of the first charge when it is planned for a later day.
FIRST_CHARGE_HOUR = 9
# A first charge planned for today happens this long after the confirmation,
# because Stripe needs the start of the billing cycle to be in the future.
FIRST_CHARGE_DELAY = timedelta(minutes=2)
# Stripe subscription statuses after which nothing else will be charged.
STRIPE_ENDED_STATUSES = ("canceled", "incomplete_expired")
STRIPE_LIVE_STATUSES = ("active", "trialing", "past_due", "unpaid", "incomplete", "paused")


class RecurringInvoice(models.Model):
    _name = "recurring.invoices"
    _description = "Cobro recurrente con Stripe"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="Referencia",
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: _("Nuevo"),
    )
    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("running", "En curso"),
            ("done", "Terminado"),
            ("cancel", "Cancelado"),
        ],
        string="Estado",
        default="draft",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
    )
    active = fields.Boolean(default=True)
    invoice_id = fields.Many2one(
        "account.move",
        string="Factura",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
        domain=[("move_type", "=", "out_invoice")],
    )
    partner_id = fields.Many2one(
        "res.partner", string="Cliente", required=True, readonly=True, index=True
    )
    company_id = fields.Many2one(
        "res.company", string="Empresa", required=True, readonly=True, index=True
    )
    currency_id = fields.Many2one("res.currency", string="Moneda", required=True, readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Responsable",
        default=lambda self: self.env.user,
        tracking=True,
        help="Recibe un aviso cuando un cobro falla.",
    )
    amount = fields.Monetary(
        string="Importe por cuota",
        required=True,
        readonly=True,
        help="Total de la factura, con impuestos. Es lo que Stripe cobra en cada cuota.",
    )
    payment_token_id = fields.Many2one("payment.token", string="Tarjeta", readonly=True)
    provider_id = fields.Many2one("payment.provider", string="Proveedor de pago", readonly=True)
    recurring_interval_count = fields.Integer(
        string="Cada", default=1, required=True, readonly=True
    )
    recurring_interval = fields.Selection(
        INTERVAL_SELECTION, string="Periodo", default="month", required=True, readonly=True
    )
    cycle_count = fields.Integer(string="Número de cuotas", default=1, required=True, readonly=True)
    first_date = fields.Date(string="Fecha del primer cobro", required=True, readonly=True)
    first_charge_at = fields.Datetime(string="Primer cobro", readonly=True, copy=False)
    end_at = fields.Datetime(
        string="Fin en Stripe",
        readonly=True,
        copy=False,
        help="Momento en que Stripe cancela sola la suscripción, justo después de la última cuota.",
    )
    send_emails = fields.Boolean(
        string="Avisar al cliente por correo",
        default=True,
        help="Envía al cliente un correo cuando se cobra una cuota y cuando se cancela el "
        "cobro recurrente. Solo si el cliente tiene correo.",
    )
    stripe_subscription_id = fields.Char(
        string="Suscripción de Stripe", readonly=True, copy=False, index=True
    )
    stripe_customer_id = fields.Char(string="Cliente de Stripe", readonly=True, copy=False)
    stripe_product_id = fields.Char(string="Producto de Stripe", readonly=True, copy=False)
    stripe_status = fields.Char(string="Estado en Stripe", readonly=True, copy=False, tracking=True)
    last_sync = fields.Datetime(string="Última sincronización", readonly=True, copy=False)
    note = fields.Html(string="Notas")
    cycle_ids = fields.One2many(
        "stripe.invoices.scheduled", "recurring_invoice_id", string="Cuotas", readonly=True
    )
    paid_count = fields.Integer(string="Cuotas cobradas", compute="_compute_cycle_stats")
    amount_paid = fields.Monetary(string="Total cobrado", compute="_compute_cycle_stats")
    next_payment_date = fields.Date(string="Próximo cobro", compute="_compute_cycle_stats")
    has_failed_cycle = fields.Boolean(string="Tiene cobros fallidos", compute="_compute_cycle_stats")
    cycle_invoice_count = fields.Integer(string="Facturas", compute="_compute_cycle_stats")

    _sql_constraints = [
        (
            "cycle_count_positive",
            "CHECK(cycle_count > 0)",
            "El número de cuotas tiene que ser mayor que cero.",
        ),
        (
            "interval_count_positive",
            "CHECK(recurring_interval_count > 0)",
            "El periodo entre cuotas tiene que ser mayor que cero.",
        ),
    ]

    def init(self):
        # One live recurrence per invoice, even if two people confirm at once.
        self.env.cr.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS recurring_invoices_one_live_per_invoice
                ON recurring_invoices (invoice_id)
             WHERE state IN ('draft', 'running')
            """
        )

    # ------------------------------------------------------------------
    # ORM
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals["name"] == _("Nuevo"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "stripe.recurring.invoice"
                ) or _("Nuevo")
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_running(self):
        if any(rec.state == "running" for rec in self):
            raise UserError(
                _("No se puede borrar un cobro recurrente en curso. Cancélalo primero.")
            )

    @api.constrains("recurring_interval", "recurring_interval_count")
    def _check_interval(self):
        for rec in self:
            limit = MAX_INTERVAL_COUNT[rec.recurring_interval]
            if rec.recurring_interval_count > limit:
                raise ValidationError(
                    _("Stripe solo permite periodos de hasta un año entre cuotas.")
                )

    @api.depends(
        "state",
        "cycle_ids.payment_status",
        "cycle_ids.amount_paid",
        "cycle_ids.payment_date",
        "cycle_ids.move_id",
    )
    def _compute_cycle_stats(self):
        for rec in self:
            paid = rec.cycle_ids.filtered(lambda c: c.payment_status == "paid")
            pending = rec.cycle_ids.filtered(
                lambda c: c.payment_status in ("unpaid", "failed")
            ).sorted(lambda c: (c.sequence, c.id))
            rec.paid_count = len(paid)
            rec.amount_paid = sum(paid.mapped("amount_paid"))
            rec.next_payment_date = rec.state == "running" and pending[:1].payment_date
            rec.has_failed_cycle = any(c.payment_status == "failed" for c in rec.cycle_ids)
            rec.cycle_invoice_count = len(rec.invoice_id | rec.cycle_ids.move_id)

    # ------------------------------------------------------------------
    # Dates
    # ------------------------------------------------------------------

    def _get_tz(self):
        tz_name = (
            self.user_id.tz
            or self.env.user.tz
            or self.company_id.partner_id.tz
            or "Europe/Madrid"
        )
        return pytz.timezone(tz_name)

    def _to_local_date(self, utc_datetime):
        return pytz.utc.localize(utc_datetime).astimezone(self._get_tz()).date()

    def _get_interval_delta(self, periods=1):
        self.ensure_one()
        return relativedelta(
            **{f"{self.recurring_interval}s": self.recurring_interval_count * periods}
        )

    def _get_first_charge_datetime(self, now=None):
        """Naive UTC moment of the first charge (end of Stripe's free period)."""
        self.ensure_one()
        now = (now or fields.Datetime.now()).replace(microsecond=0)
        tz = self._get_tz()
        today = pytz.utc.localize(now).astimezone(tz).date()
        if self.first_date <= today:
            return now + FIRST_CHARGE_DELAY
        local_moment = tz.localize(datetime.combine(self.first_date, time(FIRST_CHARGE_HOUR)))
        return local_moment.astimezone(pytz.utc).replace(tzinfo=None)

    # ------------------------------------------------------------------
    # Start
    # ------------------------------------------------------------------

    def _get_provider(self):
        self.ensure_one()
        provider = (self.provider_id or self.payment_token_id.provider_id).sudo()
        if not provider or provider.code != "stripe":
            raise UserError(_("El cobro recurrente %s no tiene proveedor Stripe.", self.name))
        return provider

    def _check_can_start(self):
        self.ensure_one()
        invoice = self.invoice_id
        token = self.payment_token_id.sudo()
        today = pytz.utc.localize(fields.Datetime.now()).astimezone(self._get_tz()).date()
        if self.state != "draft":
            raise UserError(_("Este cobro recurrente ya está en marcha o terminado."))
        if invoice.move_type != "out_invoice" or invoice.state != "posted":
            raise UserError(_("Solo se pueden cobrar facturas de cliente publicadas."))
        if self.currency_id.compare_amounts(self.amount, 0) <= 0:
            raise UserError(_("La factura tiene que tener un importe mayor que cero."))
        if not token or not token.active:
            raise UserError(_("Elige una tarjeta guardada del cliente."))
        if token.partner_id not in (self.partner_id | self.partner_id.commercial_partner_id):
            raise UserError(_("La tarjeta elegida no es de este cliente."))
        provider = token.provider_id
        if provider.code != "stripe" or provider.state not in ("enabled", "test"):
            raise UserError(_("El proveedor de la tarjeta no es un Stripe activo."))
        if not token.provider_ref:
            raise UserError(
                _("La tarjeta no está vinculada a un cliente de Stripe. Pide al cliente que "
                  "la vuelva a guardar desde el portal.")
            )
        if self.first_date < today:
            raise UserError(_("El primer cobro no puede ser anterior a hoy."))

    def _get_idempotency_key(self, step):
        uuid = self.env["ir.config_parameter"].sudo().get_param("database.uuid", "")
        return f"odoo-{uuid}-recurring-{self.id}-{step}"

    def _check_no_live_stripe_subscription(self, provider, customer):
        """Refuse to start when Stripe already charges this invoice.

        It catches subscriptions left behind by an interrupted attempt or created
        by older versions of this module.
        """
        query = urlencode({"customer": customer, "status": "all", "limit": 100})
        response = provider._stripe_make_request(f"subscriptions?{query}", method="GET")
        live = [
            sub["id"]
            for sub in response.get("data") or []
            if sub.get("status") in STRIPE_LIVE_STATUSES
            and (sub.get("metadata") or {}).get("odoo_invoice") == self.invoice_id.name
        ]
        if live:
            raise UserError(
                _(
                    "Stripe ya tiene una suscripción activa para la factura %(invoice)s "
                    "(%(subscriptions)s). Cancélala en Stripe antes de crear otra, para no "
                    "cobrar dos veces.",
                    invoice=self.invoice_id.name,
                    subscriptions=", ".join(live),
                )
            )

    def _prepare_stripe_product_payload(self):
        return {
            "name": f"{self.invoice_id.name} · {self.partner_id.display_name}"[:250],
            "metadata[odoo_recurring]": self.name,
            "metadata[odoo_invoice]": self.invoice_id.name,
        }

    def _prepare_stripe_subscription_payload(self, product_id, token, anchor, end):
        currency = self.currency_id
        unit_amount = payment_utils.to_minor_currency_units(
            self.amount, currency, arbitrary_decimal_number=CURRENCY_DECIMALS.get(currency.name)
        )
        return {
            "customer": token.provider_ref,
            "default_payment_method": token.stripe_payment_method,
            "items[0][price_data][currency]": currency.name.lower(),
            "items[0][price_data][product]": product_id,
            "items[0][price_data][unit_amount]": unit_amount,
            "items[0][price_data][recurring][interval]": self.recurring_interval,
            "items[0][price_data][recurring][interval_count]": self.recurring_interval_count,
            "items[0][quantity]": 1,
            # Nothing is charged before the first charge: the time until then is a
            # free period, and the first full charge happens when it ends. Unlike
            # billing_cycle_anchor, it may be more than one period away.
            "trial_end": stripe_tools.to_timestamp(anchor),
            "proration_behavior": "none",
            # Exactly N periods after the anchor, so the last cuota is a full one.
            "cancel_at": stripe_tools.to_timestamp(end),
            "metadata[odoo_recurring]": self.name,
            "metadata[odoo_recurring_id]": self.id,
            "metadata[odoo_invoice]": self.invoice_id.name,
            "metadata[total_cycles]": self.cycle_count,
        }

    def action_start(self):
        for rec in self:
            rec._check_can_start()
            rec.with_company(rec.company_id)._stripe_start()
        return True

    def _stripe_start(self):
        self.ensure_one()
        token = self.payment_token_id.sudo()
        provider = token.provider_id.sudo()
        if not token.stripe_payment_method:
            token._stripe_sca_migrate_customer()
        self._check_no_live_stripe_subscription(provider, token.provider_ref)
        anchor = self._get_first_charge_datetime()
        end = anchor + self._get_interval_delta(self.cycle_count)
        product = provider._stripe_make_request(
            "products",
            payload=self._prepare_stripe_product_payload(),
            idempotency_key=self._get_idempotency_key("product"),
        )
        subscription = provider._stripe_make_request(
            "subscriptions",
            payload=self._prepare_stripe_subscription_payload(product["id"], token, anchor, end),
            idempotency_key=self._get_idempotency_key("subscription"),
        )
        try:
            self.write(
                {
                    "state": "running",
                    "provider_id": provider.id,
                    "stripe_subscription_id": subscription["id"],
                    "stripe_customer_id": token.provider_ref,
                    "stripe_product_id": product["id"],
                    "stripe_status": subscription.get("status"),
                    "first_charge_at": anchor,
                    "end_at": end,
                }
            )
            self._generate_cycles(anchor)
        except Exception:
            _logger.exception("Could not save Stripe subscription %s", subscription["id"])
            provider._stripe_make_request(
                f"subscriptions/{subscription['id']}", method="DELETE", offline=True
            )
            raise
        self.message_post(
            body=_(
                "Cobro recurrente creado en Stripe (%(subscription)s): %(amount)s, %(count)s "
                "cuotas. Primer cobro el %(date)s.",
                subscription=subscription["id"],
                amount=format_amount(self.env, self.amount, self.currency_id),
                count=self.cycle_count,
                date=format_date(self.env, self._to_local_date(anchor)),
            )
        )

    def _generate_cycles(self, anchor):
        self.ensure_one()
        self.cycle_ids.unlink()
        self.env["stripe.invoices.scheduled"].create(
            [
                {
                    "recurring_invoice_id": self.id,
                    "sequence": number,
                    "payment_date": self._to_local_date(
                        anchor + self._get_interval_delta(number - 1)
                    ),
                    "amount": self.amount,
                    "payment_status": "unpaid",
                }
                for number in range(1, self.cycle_count + 1)
            ]
        )

    # ------------------------------------------------------------------
    # Stripe events
    # ------------------------------------------------------------------

    def _stripe_register_paid_invoice(self, stripe_invoice):
        """Record a paid Stripe invoice: cuota paid, Odoo invoice paid.

        Safe to call several times with the same Stripe invoice.
        :return: the cuota, or an empty recordset if nothing was recorded.
        """
        self.ensure_one()
        Cycle = self.env["stripe.invoices.scheduled"]
        amount_minor = stripe_invoice.get("amount_paid") or 0
        if stripe_invoice.get("status") != "paid" or amount_minor <= 0:
            return Cycle  # e.g. the 0 € invoice Stripe issues when the subscription starts.
        stripe_invoice_id = stripe_invoice["id"]
        cycle = self.cycle_ids.filtered(lambda c: c.stripe_invoice_id == stripe_invoice_id)
        if cycle.payment_status == "paid":
            return Cycle
        for statuses in (("unpaid", "failed"), ("cancel",)):
            # A cuota cancelled in Odoo can still be paid when Stripe's notices
            # arrive late, so it is reused before adding an extra one.
            if cycle:
                break
            cycle = self.cycle_ids.filtered(
                lambda c, s=statuses: c.payment_status in s and not c.stripe_invoice_id
            ).sorted(lambda c: (c.sequence, c.id))[:1]
        paid_at = stripe_tools.to_datetime(stripe_tools.get_paid_timestamp(stripe_invoice))
        paid_at = paid_at or fields.Datetime.now()
        amount = payment_utils.to_major_currency_units(
            amount_minor,
            self.currency_id,
            arbitrary_decimal_number=CURRENCY_DECIMALS.get(self.currency_id.name),
        )
        if not cycle:
            # More charges than planned (e.g. the subscription was extended in Stripe):
            # record them anyway, money must never go unaccounted for.
            cycle = Cycle.create(
                {
                    "recurring_invoice_id": self.id,
                    "sequence": max(self.cycle_ids.mapped("sequence") or [0]) + 1,
                    "payment_date": self._to_local_date(paid_at),
                    "amount": amount,
                }
            )
        move = cycle.move_id or self._get_cycle_invoice(paid_at)
        transaction = self._create_cycle_transaction(move, amount, stripe_invoice)
        cycle.write(
            {
                "payment_status": "paid",
                "stripe_invoice_id": stripe_invoice_id,
                "amount_paid": amount,
                "paid_date": paid_at,
                "move_id": move.id,
                "transaction_id": transaction.id,
                "failure_message": False,
            }
        )
        self.message_post(
            body=Markup(
                _("Cuota %(number)s cobrada en Stripe: %(amount)s. Factura %(invoice)s.")
            )
            % {
                "number": cycle.sequence,
                "amount": format_amount(self.env, amount, self.currency_id),
                "invoice": move._get_html_link(),
            }
        )
        if self.currency_id.compare_amounts(amount, move.amount_total) != 0:
            move.message_post(
                body=_(
                    "Stripe ha cobrado %(paid)s y la factura es de %(total)s. Revisa la "
                    "diferencia.",
                    paid=format_amount(self.env, amount, self.currency_id),
                    total=format_amount(self.env, move.amount_total, move.currency_id),
                )
            )
        self._send_payment_email(move)
        if self.state != "done" and not self.cycle_ids.filtered(
            lambda c: c.payment_status in ("unpaid", "failed", "cancel")
        ):
            self.state = "done"
        return cycle

    def _get_cycle_invoice(self, paid_at):
        """The invoice a new cuota pays: the original one first, then copies."""
        self.ensure_one()
        original = self.invoice_id
        if (
            original not in self.cycle_ids.move_id
            and original.state == "posted"
            and original.payment_state in ("not_paid", "partial")
        ):
            return original
        invoice_date = self._to_local_date(paid_at)
        copy = original.copy(
            {
                "invoice_date": invoice_date,
                "date": invoice_date,
                "invoice_origin": self.name,
            }
        )
        copy.action_post()
        return copy

    def _create_cycle_transaction(self, move, amount, stripe_invoice):
        """Create the Odoo payment of a cuota through a done Stripe transaction."""
        self.ensure_one()
        provider = self._get_provider()
        token = self.payment_token_id.sudo()
        payment_method = token.payment_method_id or provider.payment_method_ids.filtered(
            lambda m: m.code == "card"
        )[:1] or provider.payment_method_ids[:1]
        transaction = self.env["payment.transaction"].sudo().create(
            {
                "provider_id": provider.id,
                "payment_method_id": payment_method.id,
                "amount": amount,
                "currency_id": self.currency_id.id,
                "partner_id": move.partner_id.id,
                "token_id": token.id if token.active else False,
                "operation": "offline",
                "provider_reference": stripe_tools.get_payment_reference(stripe_invoice),
                "invoice_ids": [Command.set(move.ids)],
            }
        )
        transaction._set_done(
            state_message=_("Cuota cobrada por la suscripción %s.", self.stripe_subscription_id)
        )
        # The payment belongs to the company of the invoice. A branch (e.g. AGUAFLASH)
        # charges through its parent company's Stripe, but its customers may be
        # restricted to the branch: Odoo would create the payment in the parent
        # company and refuse it. The parent's bank journal is valid in the branch.
        company = move.company_id
        transaction.with_company(company)._create_payment(company_id=company.id)
        transaction._post_process()
        return transaction

    def _stripe_register_failed_invoice(self, stripe_invoice):
        self.ensure_one()
        stripe_invoice_id = stripe_invoice["id"]
        cycle = self.cycle_ids.filtered(lambda c: c.stripe_invoice_id == stripe_invoice_id)
        if not cycle:
            cycle = self.cycle_ids.filtered(
                lambda c: c.payment_status == "unpaid" and not c.stripe_invoice_id
            ).sorted(lambda c: (c.sequence, c.id))[:1]
        if not cycle or cycle.payment_status in ("paid", "cancel"):
            return cycle.browse()
        attempts = stripe_invoice.get("attempt_count") or 1
        next_attempt = stripe_tools.to_datetime(stripe_invoice.get("next_payment_attempt"))
        if next_attempt:
            retry = _(
                "Stripe lo volverá a intentar el %s.",
                format_date(self.env, self._to_local_date(next_attempt)),
            )
        else:
            retry = _("Stripe no lo volverá a intentar.")
        message = _(
            "El cobro de la cuota %(number)s ha fallado (intento %(attempts)s). %(retry)s",
            number=cycle.sequence,
            attempts=attempts,
            retry=retry,
        )
        cycle.write(
            {
                "payment_status": "failed",
                "stripe_invoice_id": stripe_invoice_id,
                "attempt_count": attempts,
                "failure_message": message,
            }
        )
        self.message_post(body=message)
        warning = self.env.ref("mail.mail_activity_data_warning", raise_if_not_found=False)
        user = self.user_id or self.create_uid
        if warning and user and not self.activity_ids.filtered(
            lambda a: a.activity_type_id == warning
        ):
            self.activity_schedule(
                "mail.mail_activity_data_warning",
                user_id=user.id,
                summary=_("Cobro de Stripe fallido"),
                note=message,
            )
        return cycle

    def _stripe_apply_subscription(self, subscription):
        """Bring the state of the Stripe subscription into Odoo."""
        self.ensure_one()
        status = subscription.get("status")
        vals = {"stripe_status": status}
        if subscription.get("cancel_at"):
            vals["end_at"] = stripe_tools.to_datetime(subscription["cancel_at"])
        if status in STRIPE_ENDED_STATUSES and self.state in ("draft", "running"):
            pending = self.cycle_ids.filtered(lambda c: c.payment_status in ("unpaid", "failed"))
            pending.write({"payment_status": "cancel"})
            vals["state"] = "cancel" if pending else "done"
            self.message_post(
                body=_("Stripe ha terminado la suscripción: no habrá más cobros.")
                if pending
                else _("Todas las cuotas están cobradas. El cobro recurrente ha terminado.")
            )
        self.write(vals)

    # ------------------------------------------------------------------
    # Manual actions and cron
    # ------------------------------------------------------------------

    def action_stripe_sync(self):
        for rec in self.filtered("stripe_subscription_id"):
            rec.with_company(rec.company_id)._stripe_sync()
        return True

    def _stripe_sync(self):
        """Fetch from Stripe what the webhook may have missed."""
        self.ensure_one()
        provider = self._get_provider()
        subscription_id = self.stripe_subscription_id
        invoices, starting_after = [], None
        while True:
            params = {"subscription": subscription_id, "limit": 100}
            if starting_after:
                params["starting_after"] = starting_after
            response = provider._stripe_make_request(
                f"invoices?{urlencode(params)}", method="GET"
            )
            page = response.get("data") or []
            invoices += page
            if not response.get("has_more") or not page:
                break
            starting_after = page[-1]["id"]
        for stripe_invoice in sorted(invoices, key=lambda i: i.get("created") or 0):
            if stripe_tools.get_subscription_id(stripe_invoice) != subscription_id:
                continue
            if stripe_invoice.get("status") == "paid":
                self._stripe_register_paid_invoice(stripe_invoice)
            elif stripe_invoice.get("status") == "open" and stripe_invoice.get("attempt_count"):
                self._stripe_register_failed_invoice(stripe_invoice)
        subscription = provider._stripe_make_request(
            f"subscriptions/{subscription_id}", method="GET"
        )
        self._stripe_apply_subscription(subscription)
        self.last_sync = fields.Datetime.now()

    @api.model
    def _cron_stripe_sync(self):
        records = self.sudo().search(
            [("state", "=", "running"), ("stripe_subscription_id", "!=", False)]
        )
        for rec in records:
            try:
                with self.env.cr.savepoint():
                    rec.with_company(rec.company_id)._stripe_sync()
            except Exception:
                _logger.exception("Stripe sync failed for recurring payment %s", rec.name)
            if not self.env.registry.in_test_mode():
                self.env.cr.commit()

    def action_cancel_subscription(self):
        for rec in self.filtered(lambda r: r.state in ("draft", "running")):
            if rec.stripe_subscription_id:
                response = rec._get_provider()._stripe_make_request(
                    f"subscriptions/{rec.stripe_subscription_id}", method="DELETE", offline=True
                )
                error = response.get("error")
                if error and error.get("code") != "resource_missing":
                    raise UserError(
                        _(
                            "Stripe no ha podido cancelar la suscripción: %s",
                            error.get("message") or error.get("code"),
                        )
                    )
                if not error:
                    rec.stripe_status = response.get("status")
            pending = rec.cycle_ids.filtered(lambda c: c.payment_status in ("unpaid", "failed"))
            pending.write({"payment_status": "cancel"})
            rec.state = "cancel"
            rec.message_post(body=_("Cobro recurrente cancelado: Stripe no hará más cobros."))
            rec._send_cancel_email()
        return True

    def action_view_invoices(self):
        self.ensure_one()
        invoices = self.invoice_id | self.cycle_ids.move_id
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_out_invoice_type"
        )
        action["domain"] = [("id", "in", invoices.ids)]
        action["context"] = {"create": False, "default_move_type": "out_invoice"}
        return action

    # ------------------------------------------------------------------
    # Emails
    # ------------------------------------------------------------------

    def _send_template(self, xmlid, record):
        """Queue an email; a mail problem never blocks the recording of a payment."""
        template = self.env.ref(f"cr_stripe_payment_recurring.{xmlid}", raise_if_not_found=False)
        if not template:
            return
        try:
            with self.env.cr.savepoint():
                template.sudo().send_mail(record.id)
        except Exception:
            _logger.exception("Could not queue email %s for %s", xmlid, record.display_name)

    def _send_payment_email(self, move):
        self.ensure_one()
        if self.send_emails and move.partner_id.email:
            self._send_template("temp_stripe_payment_success", move)

    def _send_cancel_email(self):
        self.ensure_one()
        if self.send_emails and self.partner_id.email:
            self._send_template("temp_stripe_subscription_cancel", self)
