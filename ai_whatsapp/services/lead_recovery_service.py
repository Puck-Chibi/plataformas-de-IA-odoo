import logging
from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class LeadRecoveryService(models.AbstractModel):
    _name = "ai.whatsapp.lead.recovery.service"
    _description = "WhatsApp Lead Recovery Service"

    def search_candidates(self, stage_ids=None, limit=0):
        leads = self.env["crm.lead"].sudo().search([])

        if stage_ids:
            leads = leads.filtered(lambda l: l.stage_id.id in stage_ids)
        else:
            lost_stages = self.env["crm.stage"].sudo().search([
                "|",
                ("name", "ilike", "no respondio"),
                ("name", "ilike", "perdido"),
            ])
            if lost_stages:
                leads = leads.filtered(lambda l: l.stage_id.id in lost_stages.ids)
            else:
                leads = self.env["crm.lead"]

        leads = leads.filtered(lambda l: l.partner_id and l.partner_id.phone)

        if limit > 0:
            leads = leads[:limit]

        return leads

    def generate_recovery_messages(self, leads):
        agent = self._get_crm_agent()
        if not agent:
            raise UserError("No CRM agent configured.")

        results = []
        for lead in leads:
            msg = self._generate_single_message(lead, agent)
            results.append({
                "lead_id": lead.id,
                "lead_name": lead.name,
                "partner_name": lead.partner_id.name or lead.partner_name or "",
                "phone": lead.partner_id.phone or "",
                "stage": lead.stage_id.name or "",
                "generated_message": msg,
            })
        return results

    def send_messages(self, lead_ids):
        leads = self.env["crm.lead"].sudo().browse(lead_ids)
        agent = self._get_crm_agent()
        service = self.env["ai.whatsapp.service"].sudo()

        results = []
        for lead in leads:
            try:
                msg = self._generate_single_message(lead, agent)
                success = service.send_custom_message(lead, msg)
                results.append({
                    "lead_id": lead.id,
                    "success": success,
                    "lead_name": lead.name,
                })
            except Exception as e:
                _logger.error("Failed to send recovery message for lead %s: %s", lead.name, e)
                results.append({
                    "lead_id": lead.id,
                    "success": False,
                    "lead_name": lead.name,
                })
        return results

    def _generate_single_message(self, lead, agent):
        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "lead_recovery_message")], limit=1
        )
        if not prompt_tpl:
            return "Hola, nos encantaria retomar la conversacion contigo."

        partner = lead.partner_id

        sales_history = ""
        try:
            service = self.env["ai.crm.sales.history.service"]
            history = service.get_sales_summary(partner)
            if history and history.get("summary_text"):
                sales_history = history["summary_text"]
        except Exception:
            pass

        memory_text = ""
        try:
            memory = self.env["ai.memory"].search([
                ("partner_id", "=", partner.id),
            ], limit=1)
            if memory:
                if memory.summary:
                    memory_text += f"Summary: {memory.summary}\n"
                if memory.key_facts:
                    memory_text += f"Key facts: {memory.key_facts}"
        except Exception:
            pass

        prompt_text = prompt_tpl.template.format(
            partner_name=partner.name or "",
            lead_name=lead.name or "",
            stage=lead.stage_id.name or "Unknown",
            sales_history=sales_history or "No previous sales",
            memory=memory_text or "No previous memory",
        )

        result = self._call_llm_safe(agent, prompt_text, prompt_tpl, max_tokens=500)
        if not result:
            return "Hola, nos encantaria retomar la conversacion contigo."

        return result["response"].strip()

    def _get_crm_agent(self):
        agent_id = self.env["ir.config_parameter"].sudo().get_param(
            "ai_crm.crm_agent_id"
        )
        if agent_id:
            return self.env["ai.agent"].sudo().browse(int(agent_id))
        return self.env["ai.agent"].sudo().search(
            [("technical_name", "=", "crm_agent")], limit=1
        )

    def _call_llm_safe(self, agent, prompt_text, prompt_tpl, max_tokens=500):
        try:
            from odoo.addons.ai_crm.services.common import call_llm
            return call_llm(self.env, agent, prompt_text, prompt_tpl, max_tokens=max_tokens)
        except Exception as e:
            _logger.warning("LLM call failed: %s", e)
            return None
