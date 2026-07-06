import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class CrmLead(models.Model):
    _inherit = "crm.lead"

    wa_conversation_id = fields.Many2one(
        comodel_name="ai.whatsapp.conversation",
        string="WhatsApp Conversation",
        readonly=True,
    )

    def action_send_whatsapp_template(self, stage=None):
        """Send a WhatsApp template corresponding to the given stage.
        Called by the CRM Agent after a stage change.
        Returns True if a message was sent, False otherwise.
        """
        if not stage:
            stage = self.stage_id

        template = self.env["ai.whatsapp.template"].search([
            ("stage_id", "=", stage.id),
            ("is_active", "=", True),
        ], limit=1)

        if not template:
            _logger.info("No WhatsApp template for stage %s", stage.name)
            return False

        partner = self.partner_id
        if not partner or not partner.phone:
            _logger.info("No partner or phone for lead %s", self.name)
            return False

        service = self.env["ai.whatsapp.service"].sudo()
        result = service.send_template(
            lead=self,
            template=template,
            partner=partner,
        )

        if result:
            _logger.info(
                "WhatsApp template '%s' sent for lead %s to %s",
                template.name, self.name, partner.name,
            )

        return result
