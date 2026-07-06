from odoo import models, fields


class AIProvider(models.Model):
    _name = "ai.provider"
    _description = "AI Provider"
    _order = "name"

    name = fields.Char(string="Name", required=True)
    technical_name = fields.Char(string="Technical Name", required=True)
    provider_type = fields.Selection(
        string="Provider Type",
        selection=[
            ("openai", "OpenAI"),
            ("gemini", "Gemini"),
            ("claude", "Claude"),
            ("ollama", "Ollama"),
            ("azure", "Azure OpenAI"),
        ],
        required=True,
    )
    api_key = fields.Char(
        string="API Key",
        groups="ai_core.group_ai_admin",
        help="API key for this provider (visible only to AI Admins)",
    )
    api_url = fields.Char(
        string="API URL",
        help="Custom API endpoint URL (optional)",
    )
    default_model = fields.Char(
        string="Default Model",
        help="Default model name for this provider",
    )
    is_active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    agent_ids = fields.One2many(
        comodel_name="ai.agent",
        inverse_name="provider_id",
        string="Agents",
        readonly=True,
    )
