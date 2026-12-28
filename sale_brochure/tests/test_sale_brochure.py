import base64
import io
from unittest.mock import patch

from PIL import Image

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger
from odoo.tools.pdf import PdfFileReader


def _image(color):
    stream = io.BytesIO()
    Image.new("RGB", (60, 40), color).save(stream, "PNG")
    return base64.b64encode(stream.getvalue())


@tagged("post_install", "-at_install")
class TestSaleBrochure(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_2 = cls.env["res.company"].create({"name": "Other company"})
        cls.partner = cls.env["res.partner"].create(
            {"name": "Customer", "email": "customer@example.com", "lang": "en_US"}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Test product", "image_1920": _image("green")}
        )
        cls.template = cls.env["sale.brochure.template"].create({"name": "Design"})
        cls.order = cls._create_order(
            brochure_template_id=cls.template.id, attach_brochure_to_mail=True
        )
        cls.plain_order = cls._create_order()

    @classmethod
    def _create_order(cls, **values):
        return cls.env["sale.order"].create(
            {
                "partner_id": cls.partner.id,
                "order_line": [(0, 0, {"product_id": cls.product.id})],
                **values,
            }
        )

    def _composer(self, orders, **context):
        action = orders.with_context(**context).action_quotation_send()
        return Form(self.env["mail.compose.message"].with_context(**action["context"]))

    def _brochures(self, attachments):
        return attachments.filtered(lambda a: a.name.startswith("Presentation - "))

    def _html(self, order):
        return (
            self.env["ir.actions.report"]
            ._render_qweb_html("sale_brochure.report_brochure_document", order.ids)[0]
            .decode()
        )

    def test_send_adds_brochure_to_quotation(self):
        attachments = self._composer(self.order).save().attachment_ids
        self.assertEqual(len(attachments), 2)
        self.assertEqual(
            self._brochures(attachments).name, f"Presentation - {self.order.name}.pdf"
        )

    def test_send_without_brochure(self):
        attachments = self._composer(self.plain_order).save().attachment_ids
        self.assertEqual(len(attachments), 1)
        self.assertFalse(self._brochures(attachments))

    def test_brochure_kept_when_email_template_changes(self):
        form = self._composer(self.order)
        form.template_id = self.env.ref("sale.mail_template_sale_confirmation")
        self.assertEqual(len(self._brochures(form.save().attachment_ids)), 1)

    def test_send_without_email_template(self):
        form = self._composer(self.order, hide_default_template=True)
        self.assertEqual(len(self._brochures(form.save().attachment_ids)), 1)

    def test_mass_send(self):
        orders = self.order | self.plain_order
        form = self._composer(orders, hide_default_template=True)
        form.template_id = self.env.ref("sale.email_template_edi_sale")
        composer = form.save()
        self.assertEqual(composer.composition_mode, "mass_mail")
        values = composer._prepare_mail_values(orders.ids)

        def names(order):
            attachments = self.env["ir.attachment"]
            for command in values[order.id].get("attachment_ids") or []:
                ids = [command]
                if isinstance(command, list | tuple):
                    ids = command[2] if command[0] == 6 else [command[1]]
                attachments |= attachments.browse(ids)
            return attachments.mapped("name") + [
                attachment[0] for attachment in values[order.id].get("attachments", [])
            ]

        brochure = f"Presentation - {self.order.name}.pdf"
        self.assertEqual(names(self.order).count(brochure), 1)
        self.assertEqual(len(names(self.order)), 2)
        self.assertEqual(len(names(self.plain_order)), 1)

    def test_resend_keeps_sent_document(self):
        self._composer(self.order).save()._action_send_mail()
        sent = self._brochures(self.order.message_ids.attachment_ids)
        self.assertEqual((sent.res_model, sent.res_id), ("sale.order", self.order.id))
        content = sent.raw
        self.partner.name = "Renamed customer"
        self._composer(self.order).save()._action_send_mail()
        brochures = self._brochures(self.order.message_ids.attachment_ids)
        self.assertEqual(len(brochures), 2)
        self.assertEqual(sent.raw, content)
        self.assertNotEqual((brochures - sent).raw, content)

    def test_automatic_email_has_no_brochure(self):
        template = self.env.ref("sale.email_template_edi_sale")
        values = template._generate_template(
            self.order.ids, ["attachment_ids", "report_template_ids"]
        )
        self.assertEqual(len(values[self.order.id]["attachments"]), 1)

    @mute_logger("odoo.addons.sale_brochure.models.sale_order")
    def test_failure_is_shown(self):
        with (
            patch.object(
                self.env.registry["product.product"],
                "_get_brochure_images",
                side_effect=ValueError("broken image"),
            ),
            self.assertRaisesRegex(UserError, "broken image"),
        ):
            self.order._render_brochure()

    def test_pages(self):
        self.assertEqual(self._html(self.order).count('class="page-presentacion'), 1)
        self.template.about_image = _image("blue")
        self.template.map_image = _image("red")
        self.template.primary_color = "#123456"
        html = self._html(self.order)
        self.assertEqual(html.count('class="page-presentacion'), 3)
        self.assertEqual(html.count('class="page-productos'), 1)
        self.assertIn("#123456", html)

    @mute_logger("odoo.addons.base.models.ir_actions_report")
    def test_pdf_pages_of_several_orders(self):
        reports = self.env["ir.actions.report"]
        if reports.get_wkhtmltopdf_state() not in ("ok", "upgrade"):
            self.skipTest("wkhtmltopdf is not available")
        self.template.about_image = _image("blue")
        content = reports.with_context(force_report_rendering=True)._render_qweb_pdf(
            "sale_brochure.report_brochure_document",
            (self.order | self.plain_order).ids,
        )[0]
        # Cover, company and product + cover and product
        self.assertEqual(PdfFileReader(io.BytesIO(content)).getNumPages(), 5)

    def test_paperformat(self):
        paperformat = self.env.ref("sale_brochure.paperformat_brochure_landscape")
        self.assertEqual(paperformat.header_spacing, 0)
        self.assertTrue(paperformat.disable_shrinking)

    def test_product_images(self):
        self.assertEqual(len(self.product._get_brochure_images()), 1)
        if "product_template_image_ids" in self.env["product.template"]._fields:
            self.product.product_tmpl_id.product_template_image_ids = [
                (0, 0, {"name": color, "image_1920": _image(color)})
                for color in ("red", "blue", "pink")
            ]
            self.assertEqual(len(self.product._get_brochure_images()), 3)
        self.product.product_tmpl_id.image_1920 = False
        self.product.image_1920 = False
        extra = self.product._get_brochure_images()
        self.assertIn(len(extra), (0, 3))
        self._html(self.order)

    def test_invalid_color(self):
        with self.assertRaises(ValidationError):
            self.template.accent_color = "red; }"

    def test_access(self):
        salesman = new_test_user(
            self.env, "brochure_salesman", "sales_team.group_sale_salesman"
        )
        own = self.template.with_user(salesman)
        self.assertEqual(own.name, "Design")
        with self.assertRaises(AccessError):
            own.name = "Changed"
        with self.assertRaises(AccessError):
            own.unlink()

    def test_company_isolation(self):
        manager = new_test_user(
            self.env,
            "brochure_manager",
            "sales_team.group_sale_manager",
            company_id=self.company_2.id,
            company_ids=[(6, 0, self.company_2.ids)],
        )
        shared = self.template.copy({"company_id": False})
        found = self.env["sale.brochure.template"].with_user(manager).search([])
        self.assertIn(shared, found)
        self.assertNotIn(self.template, found)
        with self.assertRaises(AccessError):
            self.template.with_user(manager).unlink()
        self.template.company_id = self.company_2
        with self.assertRaises(UserError):
            self.plain_order.brochure_template_id = self.template
