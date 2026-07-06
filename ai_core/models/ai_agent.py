from odoo import models, fields


class AIAgent(models.Model):
    _name = "ai.agent"
    _description = "AI Agent"
    _order = "name"

    name = fields.Char(string="Name", required=True)
    active = fields.Boolean(default=True)
    technical_name = fields.Char(string="Technical Name", required=True)
    description = fields.Text(string="Description")
    provider_id = fields.Many2one(
        comodel_name="ai.provider",
        string="Provider",
        help="LLM provider used by this agent",
    )
    model = fields.Char(
        string="Model",
        help="Specific model e.g. gpt-4o, gemini-2.0-flash",
    )
    temperature = fields.Float(
        string="Temperature",
        default=0.7,
        help="Creativity level (0.0 = deterministic, 1.0 = creative)",
    )
    max_tokens = fields.Integer(
        string="Max Tokens",
        default=2000,
        help="Maximum tokens per response",
    )
    system_prompt = fields.Text(
        string="System Prompt",
        help="Default system prompt for this agent",
        translate=True,
    )
    permission_ids = fields.One2many(
        comodel_name="ai.agent.permission",
        inverse_name="agent_id",
        string="Permissions",
        help="Granular permissions (governance)",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
