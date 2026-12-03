# Copyright 2025 Creyox Technologies
# Copyright 2026 Guiovany Abril (rewrite and fixes)
# License OPL-1 (see LICENSE file).
from odoo import api, fields, models


class RecurringCycle(models.Model):
    """One cuota (charge) of a recurring payment."""

    _name = "stripe.invoices.scheduled"
    _description = "Cuota de un cobro recurrente con Stripe"
    _order = "recurring_invoice_id, sequence, id"

    recurring_invoice_id = fields.Many2one(
        "recurring.invoices",
        string="Cobro recurrente",
        required=True,
        index=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(related="recurring_invoice_id.company_id", store=True)
    currency_id = fields.Many2one(related="recurring_invoice_id.currency_id")
    sequence = fields.Integer(string="Cuota", default=1)
    payment_date = fields.Date(string="Fecha prevista")
    amount = fields.Monetary(string="Importe previsto")
    payment_status = fields.Selection(
        [
            ("unpaid", "Pendiente"),
            ("paid", "Cobrada"),
            ("failed", "Fallida"),
            ("cancel", "Cancelada"),
        ],
        string="Estado",
        default="unpaid",
        required=True,
    )
    stripe_invoice_id = fields.Char(string="Factura de Stripe", index=True, copy=False)
    amount_paid = fields.Monetary(string="Importe cobrado")
    paid_date = fields.Datetime(string="Cobrada el")
    move_id = fields.Many2one("account.move", string="Factura", index="btree_not_null")
    transaction_id = fields.Many2one("payment.transaction", string="Transacción")
    attempt_count = fields.Integer(string="Intentos")
    failure_message = fields.Char(string="Detalle del fallo")

    _sql_constraints = [
        (
            "stripe_invoice_uniq",
            "UNIQUE(stripe_invoice_id)",
            "Esta factura de Stripe ya está registrada en otra cuota.",
        ),
    ]

    @api.depends("recurring_invoice_id.name", "sequence")
    def _compute_display_name(self):
        for cycle in self:
            cycle.display_name = f"{cycle.recurring_invoice_id.name} / {cycle.sequence}"
