import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class WhatsAppService(models.AbstractModel):
    _name = "ai.whatsapp.service"
    _description = "WhatsApp Service"

    def send_template(self, lead, template, partner=None):
        """Send a WhatsApp template message for a lead.
        Finds or creates a conversation, calls the provider,
        logs the message, and posts in CRM chatter.
        """
        if not partner:
            partner = lead.partner_id
        if not partner:
            raise UserError(
                _("Lead '%s' has no partner assigned.") % lead.name
            )
        if not partner.phone:
            raise UserError(
                _("Partner '%s' has no phone number configured.") % partner.name
            )

        conv = self._get_or_create_conversation(lead, partner)
        body = self._fill_template_body(template.template_body, lead, partner)
        result = self._call_provider(partner.phone, template, body)

        self.env["ai.whatsapp.message"].create({
            "conversation_id": conv.id,
            "direction": "outgoing",
            "content": body,
            "message_date": fields.Datetime.now(),
            "template_id": template.id,
            "wa_message_id": result.get("wa_message_id", ""),
            "sync_status": "sent" if result.get("success") else "failed",
        })

        conv.write({"last_message_date": fields.Datetime.now()})

        lead.message_post(
            body=(
                f"AI WhatsApp sent template '<b>{template.name}</b>':<br/>"
                f"{body}<br/>"
                f"Status: {'Sent' if result.get('success') else 'Failed'}"
            ),
            message_type="comment",
        )

        return result.get("success", False)

    def _require_partner(self, wa_phone_number):
        partner = self.env["res.partner"].search(
            [("phone", "=", wa_phone_number)], limit=1
        )
        if not partner:
            partner = self.env["res.partner"].search(
                [("mobile", "=", wa_phone_number)], limit=1
            )
        if not partner:
            raise UserError(
                _("No partner found for WhatsApp number %s. "
                  "Create a contact with this phone number first.")
                % wa_phone_number
            )
        return partner

    def receive_message(self, wa_phone_number, content, wa_message_id="", lead=None):
        """Process an incoming WhatsApp message.
        Creates or finds the conversation, logs the message,
        and posts in the CRM chatter.
        """
        partner = self._require_partner(wa_phone_number)

        if not lead:
            lead = self.env["crm.lead"].search(
                [("partner_id", "=", partner.id)], limit=1
            )

        conv = self._get_or_create_conversation(lead, partner, wa_phone_number)

        if wa_message_id:
            existing = self.env["ai.whatsapp.message"].search_count([
                ("wa_message_id", "=", wa_message_id),
            ])
            if existing:
                _logger.info("Duplicate message %s ignored", wa_message_id)
                return True

        self.env["ai.whatsapp.message"].create({
            "conversation_id": conv.id,
            "direction": "incoming",
            "content": content,
            "message_date": fields.Datetime.now(),
            "wa_message_id": wa_message_id,
            "sync_status": "delivered",
        })

        conv.write({"last_message_date": fields.Datetime.now()})

        if lead:
            lead.message_post(
                body=(
                    f"Incoming WhatsApp from {partner.name}:<br/>{content}"
                ),
                message_type="comment",
            )

        self._trigger_crm_reanalysis(wa_message_id=wa_message_id, lead=lead, partner=partner, conv=conv)

        return True

    def _trigger_crm_reanalysis(self, wa_message_id, lead, partner, conv):
        """Dispara re-análisis del lead vía CRM WhatsApp integration service."""
        try:
            if "ai.crm.whatsapp.integration.service" in self.env:
                wa_msg = self.env["ai.whatsapp.message"].sudo().search([
                    ("wa_message_id", "=", wa_message_id),
                ], limit=1) if wa_message_id else False
                if not wa_msg and conv and partner:
                    wa_msg = self.env["ai.whatsapp.message"].sudo().search([
                        ("conversation_id", "=", conv.id),
                    ], order="message_date desc", limit=1)
                if wa_msg:
                    self.env["ai.crm.whatsapp.integration.service"].sudo().on_whatsapp_message(wa_msg)
        except Exception as e:
            _logger.warning("WhatsApp CRM re-analysis trigger failed: %s", e)

    def _get_or_create_conversation(self, lead, partner, wa_phone_number=None):
        """Find existing conversation or create a new one."""
        domain = [("partner_id", "=", partner.id)]
        if lead:
            domain = [("lead_id", "=", lead.id)] | domain

        conv = self.env["ai.whatsapp.conversation"].search(domain, limit=1)
        if conv:
            if lead and not conv.lead_id:
                conv.write({"lead_id": lead.id})
            return conv

        vals = {
            "partner_id": partner.id,
            "lead_id": lead.id if lead else False,
            "phone_number": partner.phone or "",
            "wa_phone_number": wa_phone_number or partner.phone or "",
        }
        return self.env["ai.whatsapp.conversation"].create(vals)

    def _fill_template_body(self, template_text, lead, partner):
        """Replace placeholders in template body."""
        try:
            return template_text.format(
                partner_name=partner.name or "",
                lead_name=lead.name or "",
                user_name=lead.user_id.name or self.env.user.name or "",
                company_name=self.env.company.name or "",
            )
        except KeyError:
            return template_text

    def _call_provider(self, to_number, template, body):
        """Call the configured WhatsApp provider to send the message."""
        provider_type = self._get_provider_type()

        if provider_type == "meta":
            from odoo.addons.ai_whatsapp.services.meta_service import MetaWhatsAppService
            config = self._get_meta_config()
            service = MetaWhatsAppService(config)
            return service.send_template(
                to_number=to_number,
                template_name=template.technical_name,
                parameters=[body],
                language=template.language or "en",
            )

        raise UserError(
            _("WhatsApp provider '%s' is not configured or supported. "
              "Go to Settings > AI Agents > WhatsApp Integration "
              "and select a valid provider.")
            % (provider_type or "none")
        )

    def _get_provider_type(self):
        """Read the configured WhatsApp provider type from config parameters."""
        return self.env["ir.config_parameter"].sudo().get_param(
            "ai_whatsapp.provider_type", default=""
        )

    def send_custom_message(self, lead, message_content, partner=None):
        """Send a custom AI-generated WhatsApp message (not a template).
        Used for recovery messages where AI generates personalized text.
        """
        if not partner:
            partner = lead.partner_id
        if not partner:
            raise UserError(
                _("Lead '%s' has no partner assigned.") % lead.name
            )
        if not partner.phone:
            raise UserError(
                _("Partner '%s' has no phone number configured.") % partner.name
            )

        conv = self._get_or_create_conversation(lead, partner)
        result = self._call_provider_custom(partner.phone, message_content)

        self.env["ai.whatsapp.message"].create({
            "conversation_id": conv.id,
            "direction": "outgoing",
            "content": message_content,
            "message_date": fields.Datetime.now(),
            "wa_message_id": result.get("wa_message_id", ""),
            "sync_status": "sent" if result.get("success") else "failed",
        })

        conv.write({"last_message_date": fields.Datetime.now()})

        lead.message_post(
            body=(
                f"AI WhatsApp Recovery Message:<br/>"
                f"{message_content}<br/>"
                f"Status: {'Sent' if result.get('success') else 'Failed'}"
            ),
            message_type="comment",
        )

        return result.get("success", False)

    def analyze_reply_intent(self, message_content, lead, partner):
        """Use AI to analyze if a WhatsApp reply indicates real purchase interest."""
        agent = self._get_crm_agent()
        if not agent:
            return "LOW", 0, "No agent configured"

        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "lead_reply_analyzer")], limit=1
        )
        if not prompt_tpl:
            return "MEDIUM", 50, "No prompt configured"

        prompt_text = prompt_tpl.template.format(
            partner_name=partner.name or "",
            lead_name=lead.name or "",
            message=message_content,
            lead_stage=lead.stage_id.name or "",
            sales_history=lead.ai_sales_history or "",
        )

        try:
            from odoo.addons.ai_crm.services.common import call_llm
            result = call_llm(self.env, agent, prompt_text, prompt_tpl, max_tokens=300)
        except Exception:
            return "LOW", 0, "LLM call failed"

        if not result:
            return "LOW", 0, "No LLM response"

        intent = "LOW"
        confidence = 0
        reason = ""
        for line in result["response"].split("\n"):
            line = line.strip()
            if line.upper().startswith("INTENT:"):
                val = line.split(":", 1)[1].strip().upper()
                if "HIGH" in val:
                    intent = "HIGH"
                elif "MEDIUM" in val:
                    intent = "MEDIUM"
                else:
                    intent = "LOW"
            elif line.upper().startswith("CONFIDENCE:"):
                try:
                    confidence = float(line.split(":", 1)[1].strip().replace("%", ""))
                except ValueError:
                    confidence = 0
            elif line.upper().startswith("REASON:"):
                reason = line.split(":", 1)[1].strip()

        return intent, confidence, reason

    def _call_provider_custom(self, to_number, message_content):
        """Call the provider to send a custom (non-template) message."""
        provider_type = self._get_provider_type()

        if provider_type == "meta":
            from odoo.addons.ai_whatsapp.services.meta_service import MetaWhatsAppService
            config = self._get_meta_config()
            service = MetaWhatsAppService(config)
            return service.send_message(
                to_number=to_number,
                message_body=message_content,
            )

        raise UserError(
            _("WhatsApp provider '%s' is not configured or supported. "
              "Go to Settings > AI Agents > WhatsApp Integration "
              "and select a valid provider.")
            % (provider_type or "none")
        )

    def _get_crm_agent(self):
        agent_id = self.env["ir.config_parameter"].sudo().get_param(
            "ai_crm.crm_agent_id"
        )
        if agent_id:
            return self.env["ai.agent"].sudo().browse(int(agent_id))
        return self.env["ai.agent"].sudo().search(
            [("technical_name", "=", "crm_agent")], limit=1
        )

    def _get_meta_config(self):
        return {
            "phone_number_id": self.env["ir.config_parameter"].sudo().get_param(
                "ai_whatsapp.meta_phone_number_id", default=""
            ),
            "access_token": self.env["ir.config_parameter"].sudo().get_param(
                "ai_whatsapp.meta_access_token", default=""
            ),
        }
