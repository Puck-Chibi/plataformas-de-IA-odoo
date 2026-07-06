from odoo import models, fields


class AIMemory(models.Model):
    _name = "ai.memory"
    _description = "AI Agent Memory"
    _rec_name = "partner_id"

    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Partner",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    summary = fields.Text(
        string="Summary",
        help="Current summary of the relationship with this contact",
        translate=True,
    )
    last_interaction = fields.Datetime(
        string="Last Interaction",
        default=fields.Datetime.now,
    )
    key_facts = fields.Text(
        string="Key Facts",
        help="Important data points detected about this contact",
    )
    conversation_history = fields.Text(
        string="Conversation History",
        help="Compressed history of past interactions",
    )
    agent_ids = fields.Many2many(
        comodel_name="ai.agent",
        string="Agents",
        help="Agents that have interacted with this contact",
    )
    _sql_constraints = [
        (
            "unique_partner",
            "unique(partner_id, company_id)",
            "Memory already exists for this partner",
        ),
    ]
