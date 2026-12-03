# Copyright 2026 Guiovany Abril
# License OPL-1 (see LICENSE file).
import time
from datetime import datetime, time as day_time, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from ..models import stripe_tools
from ..models.recurring_invoice import FIRST_CHARGE_DELAY
from .common import StripeRecurringCommon

MADRID = pytz.timezone("Europe/Madrid")


@tagged("post_install", "-at_install")
class TestStripeRecurring(StripeRecurringCommon):
    def _today(self):
        return datetime.now(MADRID).date()

    def _local_date(self, utc_naive):
        return pytz.utc.localize(utc_naive).astimezone(MADRID).date()

    # Start -----------------------------------------------------------------

    def test_wizard_proposes_the_card_of_the_customer(self):
        wizard = self.env["stripe.make.recurring"].with_context(
            default_invoice_id=self.out_invoice.id
        ).create({})
        self.assertEqual(wizard.payment_token_id, self.token)
        self.assertEqual(wizard.amount, self.out_invoice.amount_total)
        self.assertIn("4242", wizard.summary)

    def test_start_today_charges_total_with_taxes_n_times(self):
        before = fields.Datetime.now().replace(microsecond=0)
        recurring = self._make_recurring(cycles=3, first_date=self._today())
        after = fields.Datetime.now()
        self.assertEqual(recurring.state, "running")
        self.assertEqual(recurring.stripe_subscription_id, "sub_TEST")
        self.assertEqual(recurring.amount, self.out_invoice.amount_total)

        [lookup] = self.fake_stripe.find("subscriptions", "GET")
        self.assertIn("customer=cus_TEST", lookup["endpoint"])
        [subscription] = self.fake_stripe.find("subscriptions")
        payload = subscription["payload"]
        self.assertEqual(
            payload["items[0][price_data][unit_amount]"],
            round(self.out_invoice.amount_total * 100),
            "Stripe must charge the invoice total, taxes included",
        )
        self.assertEqual(payload["items[0][price_data][currency]"], "eur")
        self.assertEqual(payload["items[0][price_data][recurring][interval]"], "month")
        self.assertEqual(payload["items[0][price_data][recurring][interval_count]"], 1)
        self.assertEqual(payload["items[0][quantity]"], 1)
        self.assertEqual(payload["proration_behavior"], "none")
        self.assertEqual(payload["customer"], "cus_TEST")
        self.assertEqual(payload["default_payment_method"], "pm_TEST")
        anchor = stripe_tools.to_datetime(payload["trial_end"])
        self.assertTrue(
            before + FIRST_CHARGE_DELAY <= anchor <= after + FIRST_CHARGE_DELAY,
            "Today means a couple of minutes after the confirmation",
        )
        self.assertEqual(
            stripe_tools.to_datetime(payload["cancel_at"]),
            anchor + relativedelta(months=3),
            "The subscription ends exactly three months after the first charge",
        )
        self.assertEqual(recurring.first_charge_at, anchor)
        self.assertTrue(subscription["key"].endswith(f"-recurring-{recurring.id}-subscription"))
        self.assertEqual(
            recurring.cycle_ids.mapped("payment_date"),
            [self._local_date(anchor + relativedelta(months=n)) for n in range(3)],
        )
        self.assertEqual(set(recurring.cycle_ids.mapped("payment_status")), {"unpaid"})

    def test_start_later_charges_that_morning(self):
        first_date = self._today() + timedelta(days=5)
        recurring = self._make_recurring(
            cycles=2, first_date=first_date, recurring_interval="week", recurring_interval_count=2
        )
        payload = self.fake_stripe.find("subscriptions")[0]["payload"]
        expected = MADRID.localize(datetime.combine(first_date, day_time(9, 0)))
        expected = expected.astimezone(pytz.utc).replace(tzinfo=None)
        self.assertEqual(payload["trial_end"], stripe_tools.to_timestamp(expected))
        self.assertEqual(payload["items[0][price_data][recurring][interval]"], "week")
        self.assertEqual(payload["items[0][price_data][recurring][interval_count]"], 2)
        self.assertEqual(
            payload["cancel_at"], stripe_tools.to_timestamp(expected + timedelta(weeks=4))
        )
        self.assertEqual(recurring.next_payment_date, first_date)
        self.assertEqual(
            recurring.cycle_ids.mapped("payment_date"),
            [first_date, first_date + timedelta(weeks=2)],
        )

    def test_interval_longer_than_a_year_is_refused(self):
        with self.assertRaisesRegex(UserError, "un año"):
            self._make_recurring(recurring_interval="month", recurring_interval_count=13)
        self.assertFalse(self.fake_stripe.find("subscriptions"))

    def test_refuses_when_stripe_already_charges_the_invoice(self):
        self.fake_stripe.live_subscriptions = [
            {
                "id": "sub_OLD",
                "status": "active",
                "metadata": {"odoo_invoice": self.out_invoice.name},
            }
        ]
        with self.assertRaisesRegex(UserError, "sub_OLD"):
            self._make_recurring()
        self.assertFalse(self.fake_stripe.find("subscriptions"))

    def test_one_live_recurring_payment_per_invoice(self):
        self._make_recurring()
        self.assertTrue(self.out_invoice.stripe_recurring_live)
        with self.assertRaises(UserError):
            self.out_invoice.action_stripe_make_recurring()

    def test_card_is_required(self):
        self.token.active = False
        with self.assertRaisesRegex(UserError, "tarjeta"):
            self._make_recurring()

    # Charges ---------------------------------------------------------------

    def test_each_charge_pays_an_invoice(self):
        recurring = self._make_recurring(cycles=3)
        service = self.env["stripe.webhook.service"]

        service.handle_event(self._event("invoice.payment_succeeded", self._stripe_invoice("in_1")))
        first = recurring.cycle_ids[0]
        self.assertEqual(first.payment_status, "paid")
        self.assertEqual(first.move_id, self.out_invoice, "The first charge pays the invoice")
        self.assertIn(self.out_invoice.payment_state, ("paid", "in_payment"))
        self.assertEqual(first.transaction_id.state, "done")
        self.assertTrue(first.transaction_id.payment_id, "An Odoo payment is created")

        service.handle_event(
            self._event("invoice.payment_succeeded", self._stripe_invoice("in_2", old_shape=True))
        )
        second = recurring.cycle_ids[1]
        self.assertEqual(second.payment_status, "paid")
        self.assertNotEqual(second.move_id, self.out_invoice)
        self.assertEqual(second.move_id.state, "posted")
        self.assertEqual(second.move_id.invoice_origin, recurring.name)
        self.assertEqual(second.move_id.amount_total, self.out_invoice.amount_total)
        self.assertIn(second.move_id.payment_state, ("paid", "in_payment"))
        self.assertEqual(second.transaction_id.provider_reference, "pi_in_2")

        service.handle_event(self._event("invoice.paid", self._stripe_invoice("in_3")))
        self.assertEqual(recurring.paid_count, 3)
        self.assertEqual(recurring.state, "done")
        self.assertEqual(recurring.cycle_invoice_count, 3)

    def test_branch_customer_is_paid_in_the_branch(self):
        """A branch charges through its parent's Stripe, and its customers may be
        restricted to the branch: the payment must be made in the branch."""
        branch = self.env["res.company"].create(
            {"name": "Sucursal de prueba", "parent_id": self.env.company.id}
        )
        self.env.user.company_ids |= branch
        customer = self.env["res.partner"].create(
            {"name": "Cliente solo de la sucursal", "company_id": branch.id}
        )
        self.env["payment.token"].create(
            {
                "provider_id": self.stripe.id,
                "payment_method_id": self.card.id,
                "partner_id": customer.id,
                "payment_details": "4242",
                "provider_ref": "cus_BRANCH",
                "stripe_payment_method": "pm_BRANCH",
            }
        )
        invoice = self.env["account.move"].with_company(branch).create(
            {
                "move_type": "out_invoice",
                "partner_id": customer.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create({"name": "Cuota", "quantity": 1, "price_unit": 50.0})
                ],
            }
        )
        invoice.action_post()
        recurring = self._make_recurring(invoice=invoice, cycles=1)
        self.env["stripe.webhook.service"].handle_event(
            self._event(
                "invoice.payment_succeeded",
                self._stripe_invoice("in_branch", amount=round(invoice.amount_total * 100)),
            )
        )
        cycle = recurring.cycle_ids
        self.assertEqual(cycle.payment_status, "paid")
        self.assertEqual(cycle.transaction_id.payment_id.company_id, branch)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))

    def test_same_charge_twice_is_recorded_once(self):
        recurring = self._make_recurring(cycles=3)
        event = self._event("invoice.payment_succeeded", self._stripe_invoice("in_1"))
        service = self.env["stripe.webhook.service"]
        service.handle_event(event)
        service.handle_event(event)
        service.handle_event(self._event("invoice.paid", self._stripe_invoice("in_1")))
        self.assertEqual(recurring.paid_count, 1)
        self.assertEqual(len(recurring.cycle_ids.transaction_id), 1)
        self.assertEqual(len(recurring.cycle_ids.move_id), 1)

    def test_zero_amount_invoice_is_ignored(self):
        recurring = self._make_recurring()
        self.env["stripe.webhook.service"].handle_event(
            self._event("invoice.payment_succeeded", self._stripe_invoice("in_0", amount=0))
        )
        self.assertEqual(recurring.paid_count, 0)

    def test_unknown_subscription_is_ignored(self):
        self._make_recurring()
        processed = self.env["stripe.webhook.service"].handle_event(
            self._event(
                "invoice.payment_succeeded",
                self._stripe_invoice("in_x", subscription="sub_OTHER"),
            )
        )
        self.assertFalse(processed)

    def test_failed_charge_then_retry(self):
        recurring = self._make_recurring(cycles=2)
        service = self.env["stripe.webhook.service"]
        retry_at = int(time.time()) + 3 * 86400
        service.handle_event(
            self._event(
                "invoice.payment_failed",
                self._stripe_invoice("in_1", status="open", next_payment_attempt=retry_at),
            )
        )
        cycle = recurring.cycle_ids[0]
        self.assertEqual(cycle.payment_status, "failed")
        self.assertTrue(recurring.has_failed_cycle)
        self.assertEqual(len(recurring.activity_ids), 1)
        # A second failure does not pile up activities.
        service.handle_event(
            self._event(
                "invoice.payment_failed",
                self._stripe_invoice("in_1", status="open", attempt_count=2),
            )
        )
        self.assertEqual(len(recurring.activity_ids), 1)
        self.assertEqual(cycle.attempt_count, 2)

        service.handle_event(self._event("invoice.payment_succeeded", self._stripe_invoice("in_1")))
        self.assertEqual(cycle.payment_status, "paid")
        self.assertFalse(cycle.failure_message)
        self.assertEqual(recurring.cycle_ids[1].payment_status, "unpaid")

    def test_extra_charge_is_never_lost(self):
        recurring = self._make_recurring(cycles=1)
        service = self.env["stripe.webhook.service"]
        service.handle_event(self._event("invoice.paid", self._stripe_invoice("in_1")))
        service.handle_event(self._event("invoice.paid", self._stripe_invoice("in_2")))
        self.assertEqual(len(recurring.cycle_ids), 2)
        self.assertEqual(recurring.paid_count, 2)

    # Subscription status, cancel and sync -------------------------------------

    def test_subscription_ended_by_stripe(self):
        recurring = self._make_recurring(cycles=3)
        service = self.env["stripe.webhook.service"]
        service.handle_event(self._event("invoice.paid", self._stripe_invoice("in_1")))
        service.handle_event(
            self._event(
                "customer.subscription.deleted",
                {"id": "sub_TEST", "object": "subscription", "status": "canceled"},
            )
        )
        self.assertEqual(recurring.state, "cancel")
        self.assertEqual(
            recurring.cycle_ids.mapped("payment_status"), ["paid", "cancel", "cancel"]
        )
        # A late notice of a charge is still recorded.
        service.handle_event(self._event("invoice.paid", self._stripe_invoice("in_2")))
        self.assertEqual(recurring.paid_count, 2)

    def test_past_due_status_is_shown(self):
        recurring = self._make_recurring()
        self.env["stripe.webhook.service"].handle_event(
            self._event(
                "customer.subscription.updated",
                {"id": "sub_TEST", "object": "subscription", "status": "past_due"},
            )
        )
        self.assertEqual(recurring.stripe_status, "past_due")
        self.assertEqual(recurring.state, "running")

    def test_cancel_stops_the_stripe_subscription(self):
        recurring = self._make_recurring(cycles=3)
        recurring.action_cancel_subscription()
        [call] = self.fake_stripe.find("subscriptions/sub_TEST", "DELETE")
        self.assertTrue(call)
        self.assertEqual(recurring.state, "cancel")
        self.assertEqual(set(recurring.cycle_ids.mapped("payment_status")), {"cancel"})
        self.assertFalse(self.out_invoice.stripe_recurring_live)

    def test_sync_recovers_missed_notices(self):
        recurring = self._make_recurring(cycles=2)
        now = int(time.time())
        self.fake_stripe.invoices = [
            self._stripe_invoice("in_2", old_shape=True, paid_at=now - 3600),
            self._stripe_invoice("in_0", amount=0, old_shape=True, paid_at=now - 3 * 86400),
            self._stripe_invoice("in_1", old_shape=True, paid_at=now - 2 * 86400),
            self._stripe_invoice(
                "in_other", old_shape=True, subscription="sub_OTHER", paid_at=now - 86400
            ),
        ]
        self.fake_stripe.subscription_status = "canceled"
        recurring.action_stripe_sync()
        self.assertEqual(recurring.cycle_ids.mapped("stripe_invoice_id"), ["in_1", "in_2"])
        self.assertEqual(recurring.state, "done")
        self.assertTrue(recurring.last_sync)

    def test_cron_sync(self):
        recurring = self._make_recurring(cycles=2)
        self.fake_stripe.invoices = [self._stripe_invoice("in_1", old_shape=True)]
        self.env["recurring.invoices"]._cron_stripe_sync()
        self.assertEqual(recurring.paid_count, 1)

    def test_running_recurring_payment_cannot_be_deleted(self):
        recurring = self._make_recurring()
        with self.assertRaises(UserError):
            recurring.unlink()

    # Emails -------------------------------------------------------------------

    def test_customer_receives_the_right_invoice(self):
        recurring = self._make_recurring(cycles=2)
        self.env["stripe.webhook.service"].handle_event(
            self._event("invoice.paid", self._stripe_invoice("in_1"))
        )
        mail = self.env["mail.mail"].search(
            [("model", "=", "account.move"), ("res_id", "=", self.out_invoice.id)]
        ).filtered(lambda m: (m.subject or "").startswith("Cobro realizado"))
        self.assertEqual(len(mail), 1)
        self.assertEqual(mail.recipient_ids, self.customer)
        self.assertEqual(recurring.cycle_ids[0].move_id, self.out_invoice)

    def test_no_email_when_disabled(self):
        recurring = self._make_recurring(cycles=2, send_emails=False)
        self.env["stripe.webhook.service"].handle_event(
            self._event("invoice.paid", self._stripe_invoice("in_1"))
        )
        mails = self.env["mail.mail"].search(
            [("model", "=", "account.move"), ("res_id", "=", self.out_invoice.id)]
        ).filtered(lambda m: (m.subject or "").startswith("Cobro realizado"))
        self.assertFalse(mails)
        self.assertEqual(recurring.paid_count, 1)

    # Webhook signature ---------------------------------------------------------

    def test_signature(self):
        service = self.env["stripe.webhook.service"]
        payload = b'{"id": "evt_1"}'
        now = int(time.time())
        self.assertTrue(service._verify_signature(payload, self._sign(payload, timestamp=now)))
        self.assertFalse(
            service._verify_signature(payload, self._sign(payload, secret="whsec_other"))
        )
        self.assertFalse(service._verify_signature(b'{"id": "evt_2"}', self._sign(payload)))
        self.assertFalse(
            service._verify_signature(payload, self._sign(payload, timestamp=now - 3600))
        )
        self.assertFalse(service._verify_signature(payload, ""))
        self.stripe.stripe_recurring_webhook_secret = False
        self.assertFalse(service._verify_signature(payload, self._sign(payload)))
