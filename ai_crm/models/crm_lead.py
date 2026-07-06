import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class CrmLead(models.Model):
    _inherit = "crm.lead"

    ai_last_summary = fields.Text(
        string="AI Last Summary",
        help="Most recent AI-generated summary of this lead",
    )
    ai_last_analysis_date = fields.Datetime(
        string="AI Last Analysis",
        help="When the AI last analyzed this lead",
    )
    ai_purchase_intent = fields.Selection(
        string="AI Purchase Intent",
        selection=[
            ("HIGH", "High"),
            ("MEDIUM", "Medium"),
            ("LOW", "Low"),
        ],
        help="Purchase intent detected by AI",
    )
    ai_sales_history = fields.Text(
        string="AI Sales History",
        help="Historical sales data gathered by AI for this lead's partner",
    )

    @api.model
    def create(self, vals):
        lead = super().create(vals)
        lead._trigger_ai_analysis()
        return lead

    def write(self, vals):
        res = super().write(vals)
        if "stage_id" in vals:
            for lead in self:
                lead._trigger_whatsapp_on_stage()
        return res

    def _trigger_ai_analysis(self):
        """Queue AI analysis for newly created leads via the agent service."""
        self.ensure_one()
        if self.env.context.get("ai_no_analyze"):
            return
        try:
            self.env["ai.crm.agent.service"].analyze_lead(self)
        except Exception as e:
            _logger.info("AI analysis trigger skipped for lead %s: %s", self.name, e)

    def _trigger_whatsapp_on_stage(self):
        self.ensure_one()
        try:
            if hasattr(self, "action_send_whatsapp_template"):
                self.action_send_whatsapp_template(self.stage_id)
        except Exception as e:
            _logger.debug("WhatsApp trigger on stage change skipped: %s", e)

    def action_ai_analyze(self):
        self.ensure_one()
        self.env["ai.crm.agent.service"].analyze_lead(self)
        return True

    def action_ai_suggest_stage(self):
        self.ensure_one()
        service = self.env["ai.crm.agent.service"]
        suggestion = service.analyze_lead(self, skip_summary=True)
        return suggestion

    def _has_pending_activities(self):
        self.ensure_one()
        return bool(
            self.env["mail.activity"].search_count(
                [
                    ("res_model", "=", "crm.lead"),
                    ("res_id", "=", self.id),
                ]
            )
        )
