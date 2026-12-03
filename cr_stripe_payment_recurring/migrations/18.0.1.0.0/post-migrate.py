# Copyright 2026 Guiovany Abril
# License OPL-1 (see LICENSE file).
"""Fill the fields that version 18.0.0.x did not have."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Token = env["payment.token"].with_context(active_test=False)
    for rec in env["recurring.invoices"].with_context(active_test=False).search([]):
        invoice = rec.invoice_id
        vals = {}
        if not rec.name or rec.name in ("Nuevo", "New"):
            vals["name"] = env["ir.sequence"].next_by_code("stripe.recurring.invoice")
        if invoice:
            vals.setdefault("partner_id", rec.partner_id.id or invoice.partner_id.id)
            vals.setdefault("company_id", rec.company_id.id or invoice.company_id.id)
            if not rec.currency_id:
                vals["currency_id"] = invoice.currency_id.id
            if not rec.amount:
                vals["amount"] = invoice.amount_total
        if not rec.payment_token_id and invoice:
            partners = invoice.partner_id | invoice.partner_id.commercial_partner_id
            vals["payment_token_id"] = Token.search(
                [("partner_id", "in", partners.ids), ("provider_id.code", "=", "stripe")],
                order="active desc, id desc",
                limit=1,
            ).id
        if not rec.provider_id:
            token = Token.browse(vals.get("payment_token_id")) or rec.payment_token_id
            vals["provider_id"] = (
                token.provider_id.id
                or env["payment.provider"].search([("code", "=", "stripe")], limit=1).id
            )
        if rec.state == "running" and not rec.stripe_subscription_id:
            vals["state"] = "cancel"
        rec.write({key: value for key, value in vals.items() if value})
        cycles = rec.cycle_ids.sorted(lambda c: (c.payment_date or rec.first_date, c.id))
        for number, cycle in enumerate(cycles, 1):
            if not cycle.sequence or cycle.sequence == 1 and number > 1:
                cycle.sequence = number
