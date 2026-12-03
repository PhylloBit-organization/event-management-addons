# Copyright 2025 Creyox Technologies
# Copyright 2026 Guiovany Abril (rewrite and fixes)
# License OPL-1 (see LICENSE file).
import hashlib
import hmac
import logging
import time

from odoo import api, models

from . import stripe_tools

_logger = logging.getLogger(__name__)

# Same tolerance as Odoo's own Stripe webhook.
SIGNATURE_TOLERANCE = 10 * 60
INVOICE_PAID_EVENTS = ("invoice.payment_succeeded", "invoice.paid")
SUBSCRIPTION_EVENTS = (
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
)


class StripeWebhookService(models.AbstractModel):
    _name = "stripe.webhook.service"
    _description = "Avisos de Stripe para los cobros recurrentes"

    @api.model
    def _verify_signature(self, payload, header, now=None):
        """Check the ``Stripe-Signature`` header against the configured secrets.

        :param bytes payload: the raw request body.
        :param str header: the ``Stripe-Signature`` header.
        """
        secrets = [
            secret
            for secret in self.env["payment.provider"]
            .sudo()
            .search([("code", "=", "stripe")])
            .mapped("stripe_recurring_webhook_secret")
            if secret
        ]
        if not secrets:
            _logger.warning(
                "Stripe recurring webhook refused: no webhook secret configured on the "
                "Stripe payment provider."
            )
            return False
        timestamp, signatures = None, []
        for item in (header or "").split(","):
            key, _sep, value = item.strip().partition("=")
            if key == "t":
                timestamp = value
            elif key == "v1":
                signatures.append(value)
        if not timestamp or not timestamp.isdigit() or not signatures:
            _logger.warning("Stripe recurring webhook refused: malformed signature header.")
            return False
        now = now or time.time()
        if abs(now - int(timestamp)) > SIGNATURE_TOLERANCE:
            _logger.warning("Stripe recurring webhook refused: outdated signature.")
            return False
        signed_payload = timestamp.encode() + b"." + payload
        for secret in secrets:
            expected = hmac.new(secret.encode(), signed_payload, hashlib.sha256).hexdigest()
            if any(hmac.compare_digest(expected, signature) for signature in signatures):
                return True
        _logger.warning("Stripe recurring webhook refused: invalid signature.")
        return False

    @api.model
    def handle_event(self, event):
        """Apply a Stripe event to the matching recurring payment.

        :return: whether the event concerned a recurring payment of this database.
        """
        event_type = event.get("type") or ""
        stripe_object = (event.get("data") or {}).get("object") or {}
        Recurring = self.env["recurring.invoices"].with_context(active_test=False)
        if event_type in INVOICE_PAID_EVENTS or event_type == "invoice.payment_failed":
            subscription_id = stripe_tools.get_subscription_id(stripe_object)
        elif event_type in SUBSCRIPTION_EVENTS:
            subscription_id = stripe_object.get("id")
        else:
            return False
        recurring = subscription_id and Recurring.search(
            [("stripe_subscription_id", "=", subscription_id)], limit=1
        )
        if not recurring:
            _logger.info("Stripe event %s ignored: unknown subscription.", event.get("id"))
            return False
        recurring = recurring.with_company(recurring.company_id)
        if event_type in INVOICE_PAID_EVENTS:
            recurring._stripe_register_paid_invoice(stripe_object)
        elif event_type == "invoice.payment_failed":
            recurring._stripe_register_failed_invoice(stripe_object)
        else:
            recurring._stripe_apply_subscription(stripe_object)
        return True
