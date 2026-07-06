from odoo import fields, models


class AIWhatsappConversation(models.Model):
    _name = "ai.whatsapp.conversation"
    _description = "WhatsApp Conversation"
    _order = "last_message_date desc"
    _rec_name = "partner_id"

    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Contact",
        required=True,
        ondelete="cascade",
    )
    lead_id = fields.Many2one(
        comodel_name="crm.lead",
        string="Related Lead",
        help="CRM lead associated with this conversation",
    )
    phone_number = fields.Char(
        string="Phone Number",
        related="partner_id.phone",
        readonly=False,
    )
    wa_phone_number = fields.Char(
        string="WhatsApp ID",
        help="WhatsApp internal ID for this contact",
    )
    state = fields.Selection(
        string="State",
        selection=[
            ("active", "Active"),
            ("archived", "Archived"),
        ],
        default="active",
    )
    last_message_date = fields.Datetime(
        string="Last Message",
        help="Date of the last message in this conversation",
    )
    message_ids = fields.One2many(
        comodel_name="ai.whatsapp.message",
        inverse_name="conversation_id",
        string="Messages",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
