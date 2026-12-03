# Copyright 2025 Creyox Technologies
# Copyright 2026 Guiovany Abril (rewrite and fixes)
# License OPL-1 (see LICENSE file).
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount, format_date

from ..models.recurring_invoice import INTERVAL_SELECTION, MAX_INTERVAL_COUNT

INTERVAL_WORDS = {
    "day": ("día", "días"),
    "week": ("semana", "semanas"),
    "month": ("mes", "meses"),
    "year": ("año", "años"),
}


class StripeMakeRecurring(models.TransientModel):
    _name = "stripe.make.recurring"
    _description = "Crear un cobro recurrente con Stripe"

    invoice_id = fields.Many2one("account.move", string="Factura", required=True, readonly=True)
    partner_id = fields.Many2one(related="invoice_id.partner_id", string="Cliente")
    company_id = fields.Many2one(related="invoice_id.company_id", string="Empresa")
    currency_id = fields.Many2one(related="invoice_id.currency_id")
    amount = fields.Monetary(related="invoice_id.amount_total", string="Importe por cuota")
    available_token_ids = fields.Many2many(
        "payment.token", compute="_compute_available_token_ids"
    )
    payment_token_id = fields.Many2one(
        "payment.token",
        string="Tarjeta",
        compute="_compute_payment_token_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', available_token_ids)]",
    )
    recurring_interval_count = fields.Integer(string="Cobrar cada", default=1)
    recurring_interval = fields.Selection(
        INTERVAL_SELECTION, string="Periodo", default="month", required=True
    )
    cycle_count = fields.Integer(string="Número de cuotas", default=12)
    first_date = fields.Date(
        string="Primer cobro",
        default=fields.Date.context_today,
        required=True,
        help="Si es hoy, Stripe hace el primer cobro en aproximadamente una hora (Stripe "
        "espera una hora antes de cobrar cada cuota). Si es otro día, "
        "lo hace ese día por la mañana.",
    )
    send_emails = fields.Boolean(string="Avisar al cliente por correo", default=True)
    summary = fields.Html(compute="_compute_summary")

    @api.depends("invoice_id")
    def _compute_available_token_ids(self):
        for wizard in self:
            invoice = wizard.invoice_id
            partner = invoice.partner_id
            if not partner:
                wizard.available_token_ids = False
                continue
            wizard.available_token_ids = self.env["payment.token"].search(
                [
                    ("partner_id", "in", (partner | partner.commercial_partner_id).ids),
                    ("provider_id.code", "=", "stripe"),
                    ("provider_id.state", "in", ("enabled", "test")),
                    ("provider_id.company_id", "in", invoice.company_id.parent_ids.ids),
                ],
                order="id desc",
            )

    @api.depends("available_token_ids")
    def _compute_payment_token_id(self):
        for wizard in self:
            if wizard.payment_token_id not in wizard.available_token_ids:
                wizard.payment_token_id = wizard.available_token_ids[:1]

    @api.depends(
        "amount",
        "currency_id",
        "payment_token_id",
        "recurring_interval",
        "recurring_interval_count",
        "cycle_count",
        "first_date",
    )
    def _compute_summary(self):
        today = fields.Date.context_today(self)
        for wizard in self:
            if not (wizard.invoice_id and wizard.cycle_count > 0 and wizard.recurring_interval_count > 0):
                wizard.summary = False
                continue
            singular, plural = INTERVAL_WORDS[wizard.recurring_interval]
            count = wizard.recurring_interval_count
            every = singular if count == 1 else f"{count} {plural}"
            if wizard.first_date and wizard.first_date <= today:
                first = _("hoy, en aproximadamente una hora")
            else:
                first = format_date(self.env, wizard.first_date)
            values = {
                "amount": format_amount(self.env, wizard.amount, wizard.currency_id),
                "every": every,
                "count": wizard.cycle_count,
                "total": format_amount(
                    self.env, wizard.amount * wizard.cycle_count, wizard.currency_id
                ),
                "card": wizard.payment_token_id.display_name or _("ninguna"),
                "first": first,
            }
            wizard.summary = Markup(
                _(
                    "Se cobrarán <b>%(amount)s</b> cada <b>%(every)s</b>, <b>%(count)s</b> "
                    "veces (en total %(total)s), con la tarjeta <b>%(card)s</b>. "
                    "Primer cobro: <b>%(first)s</b>."
                )
            ) % {key: escape(value) for key, value in values.items()}

    def _check_values(self):
        self.ensure_one()
        if self.cycle_count < 1:
            raise UserError(_("El número de cuotas tiene que ser al menos 1."))
        if self.recurring_interval_count < 1:
            raise UserError(_("El periodo entre cuotas tiene que ser al menos 1."))
        if self.recurring_interval_count > MAX_INTERVAL_COUNT[self.recurring_interval]:
            raise UserError(_("Stripe solo permite periodos de hasta un año entre cuotas."))
        if not self.payment_token_id:
            raise UserError(
                _(
                    "%s no tiene ninguna tarjeta guardada en Stripe. El cliente tiene que "
                    "guardarla primero desde el portal (Mi cuenta > Métodos de pago) o al "
                    "pagar una factura en línea.",
                    self.partner_id.display_name,
                )
            )
        if self.first_date < fields.Date.context_today(self):
            raise UserError(_("El primer cobro no puede ser anterior a hoy."))

    def action_confirm(self):
        self.ensure_one()
        self._check_values()
        invoice = self.invoice_id
        if invoice.stripe_recurring_live:
            raise UserError(_("Esta factura ya tiene un cobro recurrente en curso."))
        recurring = self.env["recurring.invoices"].create(
            {
                "invoice_id": invoice.id,
                "partner_id": invoice.partner_id.id,
                "company_id": invoice.company_id.id,
                "currency_id": invoice.currency_id.id,
                "amount": invoice.amount_total,
                "payment_token_id": self.payment_token_id.id,
                "provider_id": self.payment_token_id.provider_id.id,
                "recurring_interval": self.recurring_interval,
                "recurring_interval_count": self.recurring_interval_count,
                "cycle_count": self.cycle_count,
                "first_date": self.first_date,
                "send_emails": self.send_emails,
            }
        )
        recurring.action_start()
        return {
            "type": "ir.actions.act_window",
            "res_model": "recurring.invoices",
            "res_id": recurring.id,
            "view_mode": "form",
            "target": "current",
        }
