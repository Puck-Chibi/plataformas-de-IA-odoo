import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = "res.partner"

    ai_interest_level = fields.Selection(
        string="AI Interest",
        selection=[
            ("HIGH", "High"),
            ("MEDIUM", "Medium"),
            ("LOW", "Low"),
        ],
        help="Interest level calculated by AI",
    )
    ai_analyzed = fields.Boolean(
        string="AI Analyzed",
        default=False,
        help="Whether this contact has been analyzed by AI",
    )
    ai_analysis_date = fields.Datetime(
        string="AI Analysis Date",
        help="When the AI last analyzed this contact",
    )
    ai_classification = fields.Selection(
        string="AI Classification",
        selection=[
            ("PERSON", "Person"),
            ("COMPANY", "Company"),
        ],
        help="AI classification of this contact",
    )

    @api.model
    def create(self, vals):
        partner = super().create(vals)
        try:
            auto_analyze = self.env["ir.config_parameter"].sudo().get_param(
                "ai_crm.auto_analyze_new_partner", default="True"
            )
            if auto_analyze == "True" and not self.env.context.get("ai_no_analyze"):
                self.env["ai.crm.contact.intelligence.service"].sudo().analyze(partner)
        except Exception as e:
            _logger.warning("AI analysis failed for partner %s: %s", partner.name, e)
        return partner

    def action_ai_analyze(self):
        self.ensure_one()
        self.env["ai.crm.contact.intelligence.service"].analyze(self)
        return True
