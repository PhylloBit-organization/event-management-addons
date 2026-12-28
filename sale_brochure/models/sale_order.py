import base64
import logging

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    brochure_template_id = fields.Many2one(
        "sale.brochure.template",
        string="Presentation Template",
        check_company=True,
        help="Design of the sales presentation of this quotation.",
    )
    attach_brochure_to_mail = fields.Boolean(
        string="Attach Presentation to Email",
        help="Generate the sales presentation in PDF and attach it when the "
        "quotation is sent by email.",
    )

    def _must_attach_brochure(self):
        self.ensure_one()
        return bool(self.attach_brochure_to_mail and self.brochure_template_id)

    def _render_brochure(self):
        """Return the presentation as ``(file name, base64 content)``.

        A failure stops the sending: the user must know that the email would go
        out without the presentation.
        """
        self.ensure_one()
        report = self.env.ref("sale_brochure.action_report_sale_brochure")
        try:
            content, _report_type = self.env["ir.actions.report"]._render_qweb_pdf(
                report, self.ids
            )
        except Exception as error:
            _logger.exception("Sales presentation of order %s failed", self.id)
            raise UserError(
                _(
                    "The sales presentation of %(order)s could not be generated: "
                    "%(error)s\n\nTo send the email without it, uncheck "
                    '"Attach Presentation to Email" in the order.',
                    order=self.name,
                    error=error,
                )
            ) from error
        name = safe_eval(report.print_report_name, {"object": self})
        return f"{name}.pdf", base64.b64encode(content)

    def action_quotation_send(self):
        action = super().action_quotation_send()
        composer = action
        if action.get("res_model") != "mail.compose.message":
            # Document layout wizard: the composer is opened afterwards
            composer = action.get("context", {}).get("report_action") or {}
        if composer.get("res_model") != "mail.compose.message":
            return action

        # Read by mail.template, also if the user changes the email template
        context = dict(composer["context"], sale_brochure_attach=True)
        if (
            len(self) == 1
            and not context.get("default_template_id")
            and self._must_attach_brochure()
        ):
            # No email template to add it to. Like the attachments created by the
            # composer, it is linked to the order when the email is sent.
            name, content = self._render_brochure()
            attachment = self.env["ir.attachment"].create(
                {
                    "name": name,
                    "datas": content,
                    "res_model": "mail.compose.message",
                    "res_id": 0,
                    "type": "binary",
                }
            )
            context["default_attachment_ids"] = attachment.ids
        composer["context"] = context
        return action
