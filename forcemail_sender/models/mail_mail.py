from odoo import api, models

FORCED_EMAIL = "info@azaanimaciones.es"

class MailMail(models.Model):
    _inherit = "mail.mail"

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals["email_from"] = FORCED_EMAIL
            vals["reply_to"] = FORCED_EMAIL
        return super().create(vals_list)

    def write(self, vals):
        if "email_from" in vals or "reply_to" in vals:
            vals["email_from"] = FORCED_EMAIL
            vals["reply_to"] = FORCED_EMAIL
        return super().write(vals)

    # La clave está aquí: *args y **kwargs absorben el alias_domain_id sin generar error
    def _send(self, *args, **kwargs):
        for mail in self:
            if mail.email_from != FORCED_EMAIL or mail.reply_to != FORCED_EMAIL:
                mail.write({
                    'email_from': FORCED_EMAIL,
                    'reply_to': FORCED_EMAIL
                })
        
        return super()._send(*args, **kwargs)