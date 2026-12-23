from odoo import models


class MailTemplate(models.Model):
    _inherit = "mail.template"

    def _generate_template_attachments(
        self, res_ids, render_fields, render_results=None
    ):
        """Add the sales presentation next to the reports of the template.

        Only when the user sends the orders (context key set by
        ``sale.order.action_quotation_send``): automatic emails, such as payment
        confirmations, must not carry it.
        """
        render_results = super()._generate_template_attachments(
            res_ids, render_fields, render_results=render_results
        )
        if (
            self.model != "sale.order"
            or "report_template_ids" not in render_fields
            or not self.env.context.get("sale_brochure_attach")
            or self.env.ref("sale_brochure.action_report_sale_brochure")
            in self.report_template_ids
        ):
            return render_results
        for order in self.env["sale.order"].browse(res_ids):
            if order._must_attach_brochure():
                render_results[order.id].setdefault("attachments", []).append(
                    order._render_brochure()
                )
        return render_results
