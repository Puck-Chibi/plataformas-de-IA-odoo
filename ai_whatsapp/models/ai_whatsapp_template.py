from odoo import fields, models


class AIWhatsappTemplate(models.Model):
    _name = "ai.whatsapp.template"
    _description = "WhatsApp Message Template"
    _order = "name"

    name = fields.Char(string="Name", required=True)
    technical_name = fields.Char(string="Technical Name", required=True)
    stage_id = fields.Many2one(
        comodel_name="crm.stage",
        string="CRM Stage",
        help="When a lead reaches this stage, this template can be sent",
    )
    template_body = fields.Text(
        string="Template Body",
        required=True,
        help="Message content. Use placeholders: {partner_name}, {lead_name}, {user_name}",
        translate=True,
    )
    language = fields.Char(string="Language", default="en")
    category = fields.Selection(
        string="Category",
        selection=[
            ("marketing", "Marketing"),
            ("utility", "Utility"),
            ("authentication", "Authentication"),
        ],
        default="marketing",
    )
    is_active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
