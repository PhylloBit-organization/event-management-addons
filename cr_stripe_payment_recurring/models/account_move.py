# Copyright 2025 Creyox Technologies
# Copyright 2026 Guiovany Abril (rewrite and fixes)
# License OPL-1 (see LICENSE file).
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    stripe_recurring_ids = fields.One2many(
        "recurring.invoices", "invoice_id", string="Cobros recurrentes con Stripe"
    )
    stripe_recurring_cycle_ids = fields.One2many(
        "stripe.invoices.scheduled", "move_id", string="Cuotas de Stripe"
    )
    stripe_recurring_count = fields.Integer(
        string="Cobros recurrentes", compute="_compute_stripe_recurring"
    )
    stripe_recurring_live = fields.Boolean(compute="_compute_stripe_recurring")

    @api.depends("stripe_recurring_ids.state", "stripe_recurring_cycle_ids")
    def _compute_stripe_recurring(self):
        for move in self:
            recurrings = move._get_stripe_recurrings()
            move.stripe_recurring_count = len(recurrings)
            move.stripe_recurring_live = any(
                rec.state in ("draft", "running") for rec in move.stripe_recurring_ids
            )

    def _get_stripe_recurrings(self):
        return self.stripe_recurring_ids | self.stripe_recurring_cycle_ids.recurring_invoice_id

    def action_stripe_make_recurring(self):
        self.ensure_one()
        if self.move_type != "out_invoice" or self.state != "posted":
            raise UserError(_("Solo se pueden cobrar facturas de cliente publicadas."))
        if self.stripe_recurring_live:
            raise UserError(_("Esta factura ya tiene un cobro recurrente en curso."))
        return {
            "name": _("Cobro recurrente con Stripe"),
            "type": "ir.actions.act_window",
            "res_model": "stripe.make.recurring",
            "view_mode": "form",
            "target": "new",
            "context": {"default_invoice_id": self.id},
        }

    def action_view_stripe_recurring(self):
        self.ensure_one()
        recurrings = self._get_stripe_recurrings()
        action = {
            "name": _("Cobros recurrentes con Stripe"),
            "type": "ir.actions.act_window",
            "res_model": "recurring.invoices",
            "context": {"create": False},
        }
        if len(recurrings) == 1:
            action.update(view_mode="form", res_id=recurrings.id)
        else:
            action.update(view_mode="list,form", domain=[("id", "in", recurrings.ids)])
        return action
