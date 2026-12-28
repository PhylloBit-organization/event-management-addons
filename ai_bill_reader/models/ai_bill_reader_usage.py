from odoo import fields, models


class AiBillReaderUsage(models.Model):
    """One request to the AI: what was read, how many tokens and its cost."""

    _name = "ai.bill.reader.usage"
    _description = "AI Bill Reader Usage"
    _order = "id desc"
    _rec_name = "file_name"
    _check_company_auto = True

    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Bill",
        index="btree_not_null",
        ondelete="set null",
    )
    company_id = fields.Many2one(
        comodel_name="res.company", required=True, index=True, ondelete="cascade"
    )
    user_id = fields.Many2one(comodel_name="res.users", string="User")
    file_name = fields.Char(string="File")
    pages = fields.Integer()
    pass_number = fields.Integer(
        string="Reading",
        help="1 for the first reading of a PDF, 2 for the second, more careful "
        "one made when the numbers of the first did not add up.",
    )
    model = fields.Char(string="AI Model")
    input_tokens = fields.Integer()
    output_tokens = fields.Integer()
    cache_write_tokens = fields.Integer()
    cache_read_tokens = fields.Integer()
    cost = fields.Float(
        string="Cost (USD)",
        digits=(16, 5),
        help="Estimate from the tokens and the list prices of the model; the "
        "invoice of Anthropic is the reference.",
    )
    seconds = fields.Float(digits=(16, 1))
    request_id = fields.Char(
        string="Request ID",
        help="Identifier of the request at Anthropic, for support.",
    )
    result = fields.Char()
