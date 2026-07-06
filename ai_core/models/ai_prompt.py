from odoo import models, fields


class AIPrompt(models.Model):
    _name = "ai.prompt"
    _description = "AI Prompt Template"
    _order = "name"

    name = fields.Char(string="Name", required=True)
    technical_name = fields.Char(string="Technical Name", required=True)
    category = fields.Selection(
        string="Category",
        selection=[
            ("contact_intelligence", "Contact Intelligence"),
            ("crm", "CRM"),
            ("whatsapp", "WhatsApp"),
            ("memory", "Memory"),
            ("general", "General"),
        ],
        default="general",
    )
    template = fields.Text(
        string="Template",
        required=True,
        help="Prompt template with placeholders like {partner_name}",
        translate=True,
    )
    agent_id = fields.Many2one(
        comodel_name="ai.agent",
        string="Agent",
        help="Optional: restrict to a specific agent",
    )
    is_active = fields.Boolean(string="Active", default=True)
