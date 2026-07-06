from odoo import models, fields


class AIProviderLog(models.Model):
    _name = "ai.provider.log"
    _description = "AI Provider Token Log"
    _order = "date desc"

    provider_id = fields.Many2one(
        comodel_name="ai.provider",
        string="Provider",
        required=True,
    )
    date = fields.Datetime(
        string="Date",
        default=fields.Datetime.now,
        required=True,
    )
    model = fields.Char(string="Model")
    tokens_in = fields.Integer(string="Tokens In", default=0)
    tokens_out = fields.Integer(string="Tokens Out", default=0)
    total_tokens = fields.Integer(
        string="Total Tokens",
        compute="_compute_total_tokens",
        store=True,
    )
    cost = fields.Float(string="Cost", default=0.0)
    execution_id = fields.Many2one(
        comodel_name="ai.execution",
        string="Execution",
        ondelete="cascade",
    )

    def _compute_total_tokens(self):
        for record in self:
            record.total_tokens = record.tokens_in + record.tokens_out
