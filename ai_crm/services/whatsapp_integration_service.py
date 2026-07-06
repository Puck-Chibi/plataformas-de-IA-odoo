import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class CrmWhatsappIntegrationService(models.AbstractModel):
    _name = "ai.crm.whatsapp.integration.service"
    _description = "CRM WhatsApp Integration Service"

    def _get_whatsapp_context(self, lead, limit=20):
        """Obtiene mensajes de WhatsApp recientes para un lead y los formatea.
        Retorna string vacío si ai_whatsapp no está instalado.
        """
        if "ai.whatsapp.message" not in self.env:
            return ""

        partner = lead.partner_id
        if not partner:
            return ""

        conv = self.env["ai.whatsapp.conversation"].sudo().search([
            "|",
            ("partner_id", "=", partner.id),
            ("lead_id", "=", lead.id),
        ], limit=1)
        if not conv:
            return ""

        messages = self.env["ai.whatsapp.message"].sudo().search([
            ("conversation_id", "=", conv.id),
        ], order="message_date desc", limit=limit)

        if not messages:
            return ""

        lines = ["Conversación de WhatsApp:"]
        for msg in messages[::-1]:
            dir_label = "Cliente" if msg.direction == "incoming" else "Nosotros"
            date_str = msg.message_date.strftime("%d/%m/%Y %H:%M") if msg.message_date else ""
            lines.append(f"[{date_str}] {dir_label}: {msg.content}")
        return "\n".join(lines)

    def on_whatsapp_message(self, wa_message):
        """Disparado cuando llega un mensaje de WhatsApp.
        Busca el lead asociado y dispara un re-análisis automático.
        """
        if "ai.whatsapp.conversation" not in self.env:
            return

        conv = wa_message.conversation_id
        if not conv:
            return

        lead = conv.lead_id
        if not lead:
            partner = conv.partner_id
            if partner:
                lead = self.env["crm.lead"].sudo().search([
                    ("partner_id", "=", partner.id),
                ], order="create_date desc", limit=1)

        if not lead:
            _logger.info(
                "No lead found for WhatsApp message from %s. Skipping re-analysis.",
                conv.partner_id.name,
            )
            return

        try:
            agent = self.env["ai.crm.agent.service"]._get_crm_agent()
            if not agent:
                return
            self.env["ai.crm.agent.service"].analyze_lead(lead, skip_summary=True)
            _logger.info(
                "Lead %s re-analyzed after WhatsApp message.", lead.name
            )
            self._auto_reply(lead, agent, wa_message.content if wa_message else "")
        except Exception as e:
            _logger.warning(
                "WhatsApp re-analysis failed for lead %s: %s", lead.name, e
            )

    def _auto_reply(self, lead, agent, last_message=""):
        """Genera y envía una respuesta automática por WhatsApp si está habilitado."""
        enabled = self.env["ir.config_parameter"].sudo().get_param(
            "ai_crm.whatsapp_auto_reply", default="False"
        )
        if enabled != "True":
            return

        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "crm_whatsapp_reply")], limit=1
        )
        if not prompt_tpl:
            return

        partner = lead.partner_id
        try:
            from odoo.addons.ai_crm.services.common import call_llm

            prompt_text = prompt_tpl.template.format(
                lead_name=lead.name or "",
                partner_name=partner.name if partner else "",
                last_message=last_message or "",
                purchase_intent=lead.ai_purchase_intent or "UNKNOWN",
            )
            result = call_llm(self.env, agent, prompt_text, prompt_tpl, max_tokens=300)
            if result and result["response"].strip():
                reply = result["response"].strip()
                self.send_ai_reply(lead, reply, partner=partner)
                _logger.info("AI auto-reply sent to %s via WhatsApp", lead.name)
        except Exception as e:
            _logger.warning("AI auto-reply failed for lead %s: %s", lead.name, e)

    def send_ai_reply(self, lead, text, partner=None):
        """Envía una respuesta generada por IA vía WhatsApp.
        Usa hasattr para funcionar sin dependencia directa de ai_whatsapp.
        """
        if "ai.whatsapp.service" not in self.env:
            _logger.info("ai_whatsapp not installed. Cannot send AI reply.")
            return False

        try:
            service = self.env["ai.whatsapp.service"].sudo()
            return service.send_custom_message(lead, text, partner=partner)
        except Exception as e:
            _logger.warning("Failed to send AI WhatsApp reply: %s", e)
            return False

    def analyze_conversation(self, lead, agent):
        """Analiza la conversación completa de WhatsApp con IA
        y devuelve un resumen estructurado.
        """
        wa_context = self._get_whatsapp_context(lead, limit=50)
        if not wa_context:
            return ""

        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "crm_whatsapp_analysis")], limit=1
        )
        if not prompt_tpl:
            return wa_context

        partner = lead.partner_id
        try:
            from odoo.addons.ai_crm.services.common import call_llm

            prompt_text = prompt_tpl.template.format(
                lead_name=lead.name or "",
                partner_name=partner.name if partner else "",
                wa_conversation=wa_context,
            )
            result = call_llm(self.env, agent, prompt_text, prompt_tpl, max_tokens=500)
            if result:
                return result["response"]
        except Exception as e:
            _logger.warning("WhatsApp conversation analysis failed: %s", e)

        return wa_context
