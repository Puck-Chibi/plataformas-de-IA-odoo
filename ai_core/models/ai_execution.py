from odoo import models, fields


class AIExecution(models.Model):
    _name = "ai.execution"
    _description = "AI Execution Log"
    _order = "create_date desc"

    agent_id = fields.Many2one(
        comodel_name="ai.agent",
        string="Agent",
        required=True,
    )
    res_model = fields.Char(string="Model")
    res_id = fields.Integer(string="Record ID")
    action = fields.Char(
        string="Action",
        required=True,
        help="What the agent did",
    )
    reason = fields.Text(
        string="Reason",
        help="Natural language explanation of why this action was taken",
        translate=True,
    )
    confidence = fields.Float(
        string="Confidence (%)",
        help="Confidence level 0-100",
    )
    prompt_id = fields.Many2one(
        comodel_name="ai.prompt",
        string="Prompt",
    )
    provider_id = fields.Many2one(
        comodel_name="ai.provider",
        string="Provider",
    )
    model_used = fields.Char(string="Model Used")
    tokens_in = fields.Integer(string="Tokens In", default=0)
    tokens_out = fields.Integer(string="Tokens Out", default=0)
    cost = fields.Float(string="Cost")
    success = fields.Boolean(string="Success", default=True)
    error_message = fields.Text(string="Error Message")
    create_uid = fields.Many2one(
        comodel_name="res.users",
        string="Triggered By",
        default=lambda self: self.env.user,
    )

    def action_view_record(self):
        self.ensure_one()
        if self.res_model and self.res_id:
            return {
                "type": "ir.actions.act_window",
                "res_model": self.res_model,
                "res_id": self.res_id,
                "view_mode": "form",
            }
        return True
