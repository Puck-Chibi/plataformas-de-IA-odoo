from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # ── CRM Agent Settings ──────────────────────────────────────────
    ai_contact_agent_id = fields.Many2one(
        comodel_name="ai.agent",
        string="Contact Intelligence Agent",
        domain="[('technical_name', '=', 'contact_intelligence_agent')]",
        config_parameter="ai_crm.contact_agent_id",
        help="Agent used to analyze new contacts",
    )
    ai_crm_agent_id = fields.Many2one(
        comodel_name="ai.agent",
        string="CRM Agent",
        domain="[('technical_name', '=', 'crm_agent')]",
        config_parameter="ai_crm.crm_agent_id",
        help="Agent used to manage CRM leads",
    )

    # ── Automation Settings ─────────────────────────────────────────
    auto_analyze_new_partner = fields.Boolean(
        string="Auto-analyze new contacts",
        config_parameter="ai_crm.auto_analyze_new_partner",
        default=True,
        help="Automatically analyze new contacts with AI",
    )
    interest_threshold = fields.Selection(
        string="Min. interest for lead creation",
        selection=[
            ("LOW", "Low"),
            ("MEDIUM", "Medium"),
            ("HIGH", "High"),
        ],
        config_parameter="ai_crm.interest_threshold",
        default="MEDIUM",
        help="Minimum AI interest level required to auto-create a CRM lead",
    )
    ai_crm_cron_interval = fields.Integer(
        string="CRM Agent Cron Interval (hours)",
        config_parameter="ai_crm.cron_interval_hours",
        default=6,
        help="How often the automated CRM Agent batch analysis runs",
    )

    batch_lead_cron_limit = fields.Integer(
        string="Batch Lead Cron Limit",
        config_parameter="ai_crm.batch_lead_cron_limit",
        default=200,
        help="Maximum contacts to process per cron run when cross-referencing sales history to create leads",
    )
    ai_dry_mode = fields.Boolean(
        string="Dry Run Mode (no actual changes)",
        config_parameter="ai_crm.dry_mode",
        default=True,
        help="When enabled, AI agents log what they WOULD do without making actual changes. "
             "Disable this only after verifying behavior in a test environment.",
    )

    # ── WhatsApp Settings ───────────────────────────────────────────
    whatsapp_provider_type = fields.Selection(
        string="WhatsApp Provider",
        selection=[
            ("meta", "Meta Business API"),
            ("twilio", "Twilio"),
        ],
        config_parameter="ai_whatsapp.provider_type",
        default="meta",
        help="Which WhatsApp provider to use",
    )
    whatsapp_webhook_verify_token = fields.Char(
        string="Webhook Verify Token",
        config_parameter="ai_whatsapp.webhook_verify_token",
        help="Token used to verify the webhook with Meta",
    )
    whatsapp_meta_phone_number_id = fields.Char(
        string="Meta Phone Number ID",
        config_parameter="ai_whatsapp.meta_phone_number_id",
        help="Phone number ID from Meta Business Platform",
    )
    whatsapp_meta_access_token = fields.Char(
        string="Meta Access Token",
        config_parameter="ai_whatsapp.meta_access_token",
        help="System user access token from Meta Business Platform",
    )
    whatsapp_meta_app_secret = fields.Char(
        string="Meta App Secret",
        config_parameter="ai_whatsapp.meta_app_secret",
        help="App Secret from Meta Developer portal (used for webhook signature verification)",
    )

    # ── Default Provider ────────────────────────────────────────────
    ai_default_provider_id = fields.Many2one(
        comodel_name="ai.provider",
        string="Default AI Provider",
        domain="[('is_active', '=', True)]",
        config_parameter="ai_core.default_provider_id",
        help="Default AI provider for new agents",
    )
