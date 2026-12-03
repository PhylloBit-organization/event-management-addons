# Copyright 2026 Guiovany Abril
# License OPL-1 (see LICENSE file).
import hashlib
import hmac
import json
import time
from contextlib import contextmanager
from unittest.mock import patch

from odoo import fields
from odoo.fields import Command

from odoo.addons.account_payment.tests.common import AccountPaymentCommon
from odoo.addons.payment_stripe.tests.common import StripeCommon

STRIPE_REQUEST = (
    "odoo.addons.payment_stripe.models.payment_provider.PaymentProvider._stripe_make_request"
)
WEBHOOK_SECRET = "whsec_recurring_test"


class FakeStripe:
    """Answers the Stripe API calls of the module and records them."""

    def __init__(self):
        self.calls = []
        self.live_subscriptions = []
        self.invoices = []
        self.subscription_status = "active"

    def request(self, endpoint, payload=None, method="POST", offline=False, idempotency_key=None):
        payload = dict(payload or {})
        self.calls.append(
            {"endpoint": endpoint, "method": method, "payload": payload, "key": idempotency_key}
        )
        path = endpoint.split("?")[0]
        if path == "products":
            return {"id": "prod_TEST", "object": "product"}
        if path == "subscriptions" and method == "GET":
            return {"object": "list", "data": self.live_subscriptions, "has_more": False}
        if path == "subscriptions":
            return {
                "id": "sub_TEST",
                "object": "subscription",
                "status": "active",
                "trial_end": payload["trial_end"],
                "cancel_at": payload["cancel_at"],
            }
        if path.startswith("subscriptions/") and method == "DELETE":
            return {"id": path.split("/")[1], "object": "subscription", "status": "canceled"}
        if path.startswith("subscriptions/"):
            return {
                "id": path.split("/")[1],
                "object": "subscription",
                "status": self.subscription_status,
            }
        if path == "invoices":
            return {"object": "list", "data": self.invoices, "has_more": False}
        raise AssertionError(f"Unexpected Stripe call: {method} {endpoint}")

    def find(self, path, method="POST"):
        return [
            call
            for call in self.calls
            if call["endpoint"].split("?")[0] == path and call["method"] == method
        ]


class StripeRecurringCommon(StripeCommon, AccountPaymentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = "Europe/Madrid"
        cls.card = cls.env.ref("payment.payment_method_card")
        cls.card.active = True
        cls.stripe.write(
            {
                "journal_id": cls.company_data["default_journal_bank"].id,
                "payment_method_ids": [Command.link(cls.card.id)],
                "stripe_recurring_webhook_secret": WEBHOOK_SECRET,
            }
        )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Cliente de cobros recurrentes", "email": "cliente.recurrente@example.com"}
        )
        cls.token = cls.env["payment.token"].create(
            {
                "provider_id": cls.stripe.id,
                "payment_method_id": cls.card.id,
                "partner_id": cls.customer.id,
                "payment_details": "4242",
                "provider_ref": "cus_TEST",
                "stripe_payment_method": "pm_TEST",
            }
        )
        cls.out_invoice = cls.init_invoice(
            "out_invoice",
            partner=cls.customer,
            # Today, so that no lock date of an existing database gets in the way.
            invoice_date=fields.Date.today(),
            amounts=[100.0],
            taxes=cls.tax_sale_a if cls.tax_sale_a else None,
            post=True,
        )

    def setUp(self):
        super().setUp()
        self.fake_stripe = FakeStripe()
        fake = self.fake_stripe

        def _request(provider, endpoint, payload=None, method="POST", offline=False,
                     idempotency_key=None):
            return fake.request(endpoint, payload, method, offline, idempotency_key)

        self.startPatcher(patch(STRIPE_REQUEST, new=_request))

    # Helpers ---------------------------------------------------------------

    def _make_recurring(self, invoice=None, cycles=3, first_date=None, **values):
        invoice = invoice or self.out_invoice
        wizard = self.env["stripe.make.recurring"].with_context(
            default_invoice_id=invoice.id
        ).create({"cycle_count": cycles, **values})
        if first_date:
            wizard.first_date = first_date
        action = wizard.action_confirm()
        return self.env["recurring.invoices"].browse(action["res_id"])

    def _stripe_invoice(self, stripe_id, amount=None, status="paid", old_shape=False,
                        subscription="sub_TEST", attempt_count=1, next_payment_attempt=None,
                        paid_at=None):
        if amount is None:
            amount = round(self.out_invoice.amount_total * 100)
        paid_at = paid_at or int(time.time())
        data = {
            "id": stripe_id,
            "object": "invoice",
            "status": status,
            "amount_due": amount,
            "amount_paid": amount if status == "paid" else 0,
            "attempt_count": attempt_count,
            "next_payment_attempt": next_payment_attempt,
            "billing_reason": "subscription_cycle",
            "created": paid_at,
            "status_transitions": {"paid_at": paid_at if status == "paid" else None},
        }
        if old_shape:
            data.update(subscription=subscription, payment_intent=f"pi_{stripe_id}")
        else:
            data["parent"] = {
                "type": "subscription_details",
                "subscription_details": {"subscription": subscription, "metadata": {}},
            }
        return data

    def _event(self, event_type, stripe_object):
        return {
            "id": f"evt_{stripe_object['id']}_{event_type}",
            "object": "event",
            "type": event_type,
            "data": {"object": stripe_object},
        }

    @staticmethod
    def _sign(payload, secret=WEBHOOK_SECRET, timestamp=None):
        timestamp = str(timestamp or int(time.time()))
        signature = hmac.new(
            secret.encode(), timestamp.encode() + b"." + payload, hashlib.sha256
        ).hexdigest()
        return f"t={timestamp},v1={signature}"

    @staticmethod
    def _payload(event):
        return json.dumps(event).encode()

    @contextmanager
    def _no_mail_sending(self):
        with patch("odoo.addons.mail.models.mail_mail.MailMail.send", lambda *a, **k: True):
            yield
