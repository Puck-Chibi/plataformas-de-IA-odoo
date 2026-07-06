from odoo import fields, models


class AIWhatsappMessage(models.Model):
    _name = "ai.whatsapp.message"
    _description = "WhatsApp Message"
    _order = "message_date desc"

    conversation_id = fields.Many2one(
        comodel_name="ai.whatsapp.conversation",
        string="Conversation",
        required=True,
        ondelete="cascade",
    )
    direction = fields.Selection(
        string="Direction",
        selection=[
            ("incoming", "Incoming"),
            ("outgoing", "Outgoing"),
        ],
        required=True,
    )
    content = fields.Text(string="Content", required=True)
    message_date = fields.Datetime(
        string="Date",
        default=fields.Datetime.now,
        required=True,
    )
    template_id = fields.Many2one(
        comodel_name="ai.whatsapp.template",
        string="Template",
        help="Template used if this was a template message",
    )
    wa_message_id = fields.Char(
        string="WhatsApp Message ID",
        help="Message ID from the WhatsApp provider for deduplication",
    )
    sync_status = fields.Selection(
        string="Sync Status",
        selection=[
            ("pending", "Pending"),
            ("sent", "Sent"),
            ("delivered", "Delivered"),
            ("read", "Read"),
            ("failed", "Failed"),
        ],
        default="pending",
    )
