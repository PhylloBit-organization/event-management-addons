# Copyright 2026 Guiovany Abril
# License OPL-1 (see LICENSE file).
from odoo import fields, models


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    stripe_recurring_webhook_secret = fields.Char(
        string="Secreto del webhook de cobros recurrentes",
        help="Secreto de firma (whsec_...) del destino de webhook de Stripe que apunta "
        "a /stripe/webhook. Sin él, Odoo rechaza los avisos de Stripe sobre los "
        "cobros recurrentes.",
        groups="base.group_system",
        copy=False,
    )
