from odoo import models, fields


class AIAgentPermission(models.Model):
    _name = "ai.agent.permission"
    _description = "AI Agent Permission"
    _rec_name = "action"

    agent_id = fields.Many2one(
        comodel_name="ai.agent",
        string="Agent",
        required=True,
        ondelete="cascade",
    )
    action = fields.Selection(
        string="Action",
        selection=[
            ("create_opportunity", "Create Opportunities"),
            ("change_stage", "Change Stage"),
            ("create_activity", "Create Activities"),
            ("create_quotation", "Create Quotations"),
            ("send_whatsapp", "Send WhatsApp"),
            ("send_email", "Send Email"),
            ("read_partner", "Read Contact Data"),
            ("write_partner", "Write Contact Data"),
            ("confirm_sale", "Confirm Sales"),
            ("create_invoice", "Create Invoices"),
            ("modify_price", "Modify Prices"),
            ("archive_record", "Archive Records"),
        ],
        required=True,
    )
    allowed = fields.Boolean(
        string="Allowed",
        default=True,
        help="Uncheck to explicitly deny this action",
    )
