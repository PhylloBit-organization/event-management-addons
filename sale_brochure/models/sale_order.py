import base64
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    brochure_template_id = fields.Many2one(
        'sale.brochure.template', 
        string='Plantilla de Presentación',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help='Selecciona qué diseño de catálogo se enviará con este presupuesto.'
    )

    attach_brochure_to_mail = fields.Boolean(
        string='Adjuntar presentación comercial al correo',
        default=False,
        help='Si está marcado, se generará la presentación comercial en PDF y se adjuntará automáticamente al asistente de correo.'
    )

    def _generate_brochure_attachment(self):
        """
        Genera el PDF de la presentación comercial utilizando el reporte QWeb.
        Busca si ya existe un adjunto previo con el mismo nombre para este presupuesto
        y actualiza sus datos binarios en lugar de duplicar registros (Problema 4).
        """
        self.ensure_one()
        report_name = 'sale_brochure.report_brochure_document'
        report_action = self.env['ir.actions.report']._get_report_from_name(report_name)
        if not report_action:
            return False

        try:
            # Generamos el contenido binario del PDF
            pdf_content, _ = report_action._render_qweb_pdf(
                report_action.report_name,
                res_ids=self.ids,
            )
            attachment_name = f"Presentación - {self.name}.pdf"

            # Buscamos si ya existe un adjunto previo con el mismo nombre para esta orden
            existing_attachment = self.env['ir.attachment'].search([
                ('res_model', '=', 'sale.order'),
                ('res_id', '=', self.id),
                ('name', '=', attachment_name)
            ], limit=1)

            if existing_attachment:
                # Actualizamos los datos para mantener la información más fresca sin llenar de duplicados la DB
                existing_attachment.write({
                    'datas': base64.b64encode(pdf_content)
                })
                return existing_attachment
            else:
                # Si no existe, creamos el adjunto asociándolo al presupuesto
                attachment = self.env['ir.attachment'].create({
                    'name': attachment_name,
                    'type': 'binary',
                    'datas': base64.b64encode(pdf_content),
                    'res_model': 'sale.order',
                    'res_id': self.id,
                    'mimetype': 'application/pdf'
                })
                return attachment
        except Exception:
            _logger.exception("Error generando la presentación visual en PDF para el presupuesto %s", self.name)
            return False

    def action_quotation_send(self):
        """
        Sobrescribe la acción nativa de envío para inyectar nuestro archivo adjunto
        en la variable 'default_attachment_ids' del contexto que lee el asistente.
        """
        action = super(SaleOrder, self).action_quotation_send()

        if isinstance(action, dict) and action.get('context'):
            ctx = dict(action.get('context', {}))

            # Solo actuamos si el check está activo y hay una plantilla seleccionada
            if self.attach_brochure_to_mail and self.brochure_template_id:
                attachment = self._generate_brochure_attachment()
                if attachment:
                    existing_attachments = ctx.get('default_attachment_ids', [])

                    # Unificamos formatos para asegurar que Odoo 18 lea una lista de enteros limpia
                    ids = []
                    if isinstance(existing_attachments, list):
                        for item in existing_attachments:
                            if isinstance(item, int):
                                ids.append(item)
                            elif isinstance(item, (list, tuple)) and len(item) == 3 and item[0] == 6:
                                ids.extend(item[2])
                            elif isinstance(item, (list, tuple)) and len(item) == 3 and item[0] == 4:
                                ids.append(item[1])
                    elif isinstance(existing_attachments, int):
                        ids.append(existing_attachments)

                    # ---> INICIO DEL AJUSTE QUIRÚRGICO <---
                    template_id = ctx.get('default_template_id')
                    if template_id:
                        template = self.env['mail.template'].browse(template_id)
                        
                        if template.exists() and template.report_template_ids:
                            report = template.report_template_ids[0]
                            
                            pdf_content, _ = report._render_qweb_pdf(report.report_name, res_ids=self.ids)
                            
                            # Odoo 18 eliminó 'report_name' de la plantilla.
                            # Nombramos el PDF directamente con el número del documento (Ej: SO0045.pdf)
                            std_attachment_name = f"Presupuesto - {self.name}.pdf"
                            
                            # Buscamos si ya existe para evitar llenar la DB de duplicados
                            std_attachment = self.env['ir.attachment'].search([
                                ('res_model', '=', 'sale.order'),
                                ('res_id', '=', self.id),
                                ('name', '=', std_attachment_name)
                            ], limit=1)
                            
                            if std_attachment:
                                std_attachment.write({'datas': base64.b64encode(pdf_content)})
                            else:
                                std_attachment = self.env['ir.attachment'].create({
                                    'name': std_attachment_name,
                                    'type': 'binary',
                                    'datas': base64.b64encode(pdf_content),
                                    'res_model': 'sale.order',
                                    'res_id': self.id,
                                    'mimetype': 'application/pdf'
                                })
                            
                            # Sumamos el presupuesto a la lista combinada
                            if std_attachment.id not in ids:
                                ids.append(std_attachment.id)
                    # ---> FIN DEL AJUSTE QUIRÚRGICO <---

                    # Sumamos la presentación comercial a la lista combinada
                    if attachment.id not in ids:
                        ids.append(attachment.id)

                    # Guardamos la lista combinada final
                    ctx['default_attachment_ids'] = ids
                    action['context'] = ctx

        return action

class MailTemplate(models.Model):
    _inherit = 'mail.template'

    def generate_email(self, res_ids, fields=None):
        """
        Sobrescribe la generación de plantillas de correo. Si el modelo es sale.order, 
        inyecta el adjunto del catálogo comercial de forma dinámica. Esto blinda el flujo 
        por si el usuario cambia de plantilla de correo dentro del asistente (Problema 1 y 3).
        """
        results = super(MailTemplate, self).generate_email(res_ids, fields=fields)
        
        if self.model == 'sale.order':
            # Odoo puede enviar res_ids como entero único o lista de enteros
            is_multi = isinstance(results, dict) and all(isinstance(k, int) for k in results.keys())
            
            if is_multi:
                for order_id, values in results.items():
                    order = self.env['sale.order'].browse(order_id)
                    if order.exists() and order.attach_brochure_to_mail and order.brochure_template_id:
                        attachment = order._generate_brochure_attachment()
                        if attachment:
                            attachment_ids = values.setdefault('attachment_ids', [])
                            if attachment.id not in attachment_ids:
                                attachment_ids.append(attachment.id)
            else:
                # Caso fallback si devuelve un diccionario plano de valores para un solo registro
                res_id = res_ids[0] if isinstance(res_ids, list) else res_ids
                if res_id:
                    order = self.env['sale.order'].browse(res_id)
                    if order.exists() and order.attach_brochure_to_mail and order.brochure_template_id:
                        attachment = order._generate_brochure_attachment()
                        if attachment:
                            attachment_ids = results.setdefault('attachment_ids', [])
                            if attachment.id not in attachment_ids:
                                attachment_ids.append(attachment.id)
                                
        return results