# Copyright 2025 Creyox Technologies
# Copyright 2026 Guiovany Abril (rewrite and fixes)
# License OPL-1 (see LICENSE file).
import json
import logging

from odoo import SUPERUSER_ID, http
from odoo.http import request

_logger = logging.getLogger(__name__)


class StripeRecurringWebhook(http.Controller):
    _webhook_url = "/stripe/webhook"

    @http.route(_webhook_url, type="http", auth="public", methods=["POST"], csrf=False)
    def stripe_webhook(self, **kwargs):
        """Receive the Stripe events of the recurring payments.

        Only signed events are accepted. A processing error answers 500 so that
        Stripe sends the event again later; nothing half-done is kept.
        """
        payload = request.httprequest.get_data()
        # As superuser: the recurring payment may belong to any company.
        service = request.env["stripe.webhook.service"].with_user(SUPERUSER_ID).sudo()
        signature = request.httprequest.headers.get("Stripe-Signature", "")
        if not service._verify_signature(payload, signature):
            return request.make_response("Invalid signature", status=400)
        try:
            event = json.loads(payload)
        except ValueError:
            return request.make_response("Invalid payload", status=400)
        try:
            with request.env.cr.savepoint():
                service.handle_event(event)
        except Exception:
            _logger.exception(
                "Error while processing Stripe event %s (%s)", event.get("id"), event.get("type")
            )
            return request.make_response("Error", status=500)
        return request.make_response("OK", status=200)
