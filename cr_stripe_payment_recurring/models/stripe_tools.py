# Copyright 2026 Guiovany Abril
# License OPL-1 (see LICENSE file).
"""Helpers to read Stripe objects whatever API version shaped them.

Requests go through Odoo's Stripe helper (pinned to an old API version), while
webhook payloads use the version chosen on the Stripe endpoint, so the same
data can come in two shapes.
"""

import calendar
from datetime import datetime, timezone


def _object_id(value):
    if isinstance(value, dict):
        return value.get("id")
    return value or None


def get_subscription_id(stripe_invoice):
    """Return the id of the subscription that billed a Stripe invoice."""
    subscription = _object_id(stripe_invoice.get("subscription"))
    if subscription:
        return subscription
    parent = stripe_invoice.get("parent") or {}
    details = parent.get("subscription_details") or {}
    subscription = _object_id(details.get("subscription"))
    if subscription:
        return subscription
    for line in (stripe_invoice.get("lines") or {}).get("data") or []:
        subscription = _object_id(line.get("subscription"))
        if subscription:
            return subscription
        line_parent = line.get("parent") or {}
        item_details = line_parent.get("subscription_item_details") or {}
        subscription = _object_id(item_details.get("subscription"))
        if subscription:
            return subscription
    return None


def get_payment_reference(stripe_invoice):
    """Return the most useful Stripe reference of the payment of an invoice."""
    for key in ("payment_intent", "charge"):
        reference = _object_id(stripe_invoice.get(key))
        if reference:
            return reference
    for payment in (stripe_invoice.get("payments") or {}).get("data") or []:
        details = payment.get("payment") or {}
        reference = _object_id(details.get("payment_intent")) or _object_id(
            details.get("charge")
        )
        if reference:
            return reference
    return stripe_invoice.get("id")


def get_paid_timestamp(stripe_invoice):
    transitions = stripe_invoice.get("status_transitions") or {}
    return transitions.get("paid_at") or stripe_invoice.get("created")


def to_datetime(timestamp):
    """Stripe timestamp -> naive UTC datetime (Odoo's convention)."""
    if not timestamp:
        return None
    return datetime.fromtimestamp(int(timestamp), tz=timezone.utc).replace(tzinfo=None)


def to_timestamp(value):
    """Naive UTC datetime (Odoo's convention) -> Stripe timestamp."""
    return calendar.timegm(value.utctimetuple())
