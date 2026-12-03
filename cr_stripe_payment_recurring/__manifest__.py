# Copyright 2025 Creyox Technologies
# Copyright 2026 Guiovany Abril (rewrite and fixes)
# License OPL-1 (see LICENSE file).
{
    "name": "Cobros recurrentes con Stripe",
    "summary": "Cobra una factura cada día, semana, mes o año con la tarjeta "
    "guardada del cliente en Stripe, y registra cada cobro en Odoo.",
    "version": "18.0.1.0.1",
    "category": "Accounting/Payment Providers",
    "author": "Creyox Technologies, Guiovany Abril",
    "maintainers": ["Guiovany Abril"],
    "website": "https://www.creyox.com",
    "license": "OPL-1",
    "depends": ["account_payment", "payment_stripe", "mail"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/ir_cron_data.xml",
        "data/mail_template_data.xml",
        "views/recurring_invoice_views.xml",
        "views/account_move_views.xml",
        "views/payment_provider_views.xml",
        "wizards/stripe_make_recurring_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
