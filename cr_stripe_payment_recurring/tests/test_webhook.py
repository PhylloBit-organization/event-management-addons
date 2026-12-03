# Copyright 2026 Guiovany Abril
# License OPL-1 (see LICENSE file).
from odoo.tests import HttpCase, tagged

from .common import StripeRecurringCommon

WEBHOOK_URL = "/stripe/webhook"


@tagged("post_install", "-at_install")
class TestStripeRecurringWebhook(StripeRecurringCommon, HttpCase):
    def _post(self, payload, signature):
        return self.url_open(
            WEBHOOK_URL,
            data=payload,
            headers={"Content-Type": "application/json", "Stripe-Signature": signature},
        )

    def test_signed_event_is_applied(self):
        recurring = self._make_recurring(cycles=2)
        payload = self._payload(
            self._event("invoice.payment_succeeded", self._stripe_invoice("in_1"))
        )
        response = self._post(payload, self._sign(payload))
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        self.assertEqual(recurring.cycle_ids[0].payment_status, "paid")

    def test_unsigned_event_is_refused(self):
        recurring = self._make_recurring(cycles=2)
        payload = self._payload(
            self._event("invoice.payment_succeeded", self._stripe_invoice("in_1"))
        )
        response = self._post(payload, self._sign(payload, secret="whsec_attacker"))
        self.assertEqual(response.status_code, 400)
        response = self._post(payload, "")
        self.assertEqual(response.status_code, 400)
        self.env.invalidate_all()
        self.assertEqual(recurring.paid_count, 0)

    def test_irrelevant_event_is_acknowledged(self):
        payload = self._payload(self._event("charge.succeeded", {"id": "ch_1"}))
        response = self._post(payload, self._sign(payload))
        self.assertEqual(response.status_code, 200)
