import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.ai_core.services.governance_service import GovernanceService
from odoo.addons.ai_core.services.explainability_service import ExplainabilityService
from odoo.addons.ai_crm.services.common import get_provider_service, call_llm

_logger = logging.getLogger(__name__)


class CRMAgentService(models.AbstractModel):
    _name = "ai.crm.agent.service"
    _description = "CRM Agent Service"

    def cron_batch_analysis(self):
        """Called by cron. Analyzes active leads not analyzed in the configured interval."""
        dry = self.env["ir.config_parameter"].sudo().get_param(
            "ai_crm.dry_mode", default="True"
        )
        interval_hours = int(
            self.env["ir.config_parameter"].sudo().get_param(
                "ai_crm.cron_interval_hours", default=6
            )
        )
        since = fields.Datetime.subtract(
            fields.Datetime.now(), hours=interval_hours
        )
        leads = self.env["crm.lead"].search([
            "|",
            ("ai_last_analysis_date", "<=", since),
            ("ai_last_analysis_date", "=", False),
            ("stage_id.is_won", "=", False),
        ], limit=100)
        count = 0
        if dry == "True":
            _logger.info("=== DRY RUN: CRM Agent would analyze %s leads ===", len(leads))
            for lead in leads[:5]:  # Only log first 5
                _logger.info(
                    "  [WOULD ANALYZE] Lead '%s' (id=%s, stage=%s, partner=%s)",
                    lead.name, lead.id, lead.stage_id.name, lead.partner_id.name,
                )
            return len(leads)
        for lead in leads:
            try:
                self.analyze_lead(lead)
                count += 1
            except UserError as e:
                _logger.info("Cron skipped lead %s: %s", lead.name, e)
            except Exception as e:
                _logger.error("Cron failed on lead %s: %s", lead.name, e)
        _logger.info("CRM Agent cron analyzed %s leads", count)
        return count

    def _raise_if_no_agent(self, agent):
        if not agent:
            raise UserError(
                "No CRM agent configured. Go to Settings > AI Agents "
                "and assign a CRM Agent."
            )

    def analyze_lead(self, lead, skip_summary=False):
        self = self.sudo()
        agent = self._get_crm_agent()
        self._raise_if_no_agent(agent)

        if not GovernanceService.check_permission(agent, "read_partner"):
            raise UserError(
                "CRM agent '%s' does not have 'read_partner' permission. "
                "Update agent permissions in AI > Agents." % agent.name
            )

        memory = self._get_or_create_memory(lead)
        context = self._gather_context(lead, memory)

        if not skip_summary:
            summary = self._summarize(lead, context, agent)
            lead.write({
                "ai_last_summary": summary,
                "ai_last_analysis_date": fields.Datetime.now(),
            })
            self._update_memory(lead, agent, memory, summary)

        intent = self._detect_purchase_intent(lead, context, agent)
        lead.write({"ai_purchase_intent": intent})

        suggestion = self._suggest_stage_change(lead, context, intent, agent)
        if suggestion and suggestion.get("confidence", 0) > 70:
            self._apply_stage_change(lead, suggestion, agent)

        if intent in ("HIGH", "MEDIUM"):
            self._decide_next_actions(lead, agent, intent, suggestion)
        elif intent == "LOW":
            self._notify_human(lead, agent, intent, suggestion, "Low purchase intent detected. Manual review recommended.")

        return suggestion

    def _get_crm_agent(self):
        agent_id = self.env["ir.config_parameter"].sudo().get_param(
            "ai_crm.crm_agent_id"
        )
        if agent_id:
            return self.env["ai.agent"].sudo().browse(int(agent_id))
        return self.env["ai.agent"].sudo().search(
            [("technical_name", "=", "crm_agent")], limit=1
        )

    def _gather_context(self, lead, memory=None):
        messages = self.env["mail.message"].search([
            ("model", "=", "crm.lead"),
            ("res_id", "=", lead.id),
            ("message_type", "!=", "notification"),
        ], order="date desc", limit=50)

        activities = self.env["mail.activity"].search([
            ("res_model", "=", "crm.lead"),
            ("res_id", "=", lead.id),
        ], order="date_deadline desc", limit=20)

        memory_summary = ""
        if memory and memory.summary:
            memory_summary = f"Customer history: {memory.summary}"
            if memory.key_facts:
                memory_summary += f"\nKey facts: {memory.key_facts}"

        sales_history = self._get_sales_history(lead)

        partner_notes = ""
        if lead.partner_id and lead.partner_id.comment:
            partner_notes = lead.partner_id.comment

        whatsapp_context = ""
        if "ai.crm.whatsapp.integration.service" in self.env:
            try:
                whatsapp_context = self.env[
                    "ai.crm.whatsapp.integration.service"
                ]._get_whatsapp_context(lead)
            except Exception:
                pass

        return {
            "lead_name": lead.name or "",
            "partner": lead.partner_id.name or lead.partner_name or "",
            "stage": lead.stage_id.name or "",
            "expected_revenue": lead.expected_revenue or 0,
            "messages": [m.body for m in messages if m.body],
            "activities": [
                f"{a.activity_type_id.name}: {a.note or ''}"
                for a in activities
            ],
            "memory": memory_summary,
            "sales_history": sales_history,
            "partner_notes": partner_notes,
            "whatsapp": whatsapp_context,
        }

    def _get_sales_history(self, lead):
        partner = lead.partner_id
        if not partner:
            return ""
        try:
            service = self.env["ai.crm.sales.history.service"]
            return service.get_sales_summary(partner)["summary_text"]
        except Exception as e:
            _logger.debug("Sales history fetch failed: %s", e)
            return ""

    def _summarize(self, lead, context, agent):
        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "crm_summarize")], limit=1
        )
        if not prompt_tpl:
            return "Summary unavailable."

        memory_block = ""
        if context.get("memory"):
            memory_block = f"\nCustomer Memory:\n{context['memory']}\n"

        sales_block = ""
        if context.get("sales_history"):
            sales_block = f"\nSales History:\n{context['sales_history']}\n"

        notes_block = ""
        if context.get("partner_notes"):
            notes_block = f"\nPartner Notes:\n{context['partner_notes']}\n"

        whatsapp_block = ""
        if context.get("whatsapp"):
            whatsapp_block = f"\nWhatsApp conversation:\n{context['whatsapp']}\n"

        try:
            prompt_text = prompt_tpl.template.format(
                lead_name=context["lead_name"],
                partner_name=context["partner"],
                messages="\n".join(context["messages"][-10:]) or "No messages",
                notes=memory_block,
                activities="\n".join(context["activities"][-5:]) or "No activities",
                sales_history=sales_block,
                partner_notes=notes_block,
                whatsapp=whatsapp_block,
            )
        except KeyError:
            prompt_text = prompt_tpl.template.format(
                lead_name=context["lead_name"],
                partner_name=context["partner"],
                messages="\n".join(context["messages"][-10:]) or "No messages",
                notes=memory_block,
                activities="\n".join(context["activities"][-5:]) or "No activities",
            )

        result = call_llm(self.env, agent, prompt_text, prompt_tpl)
        if not result:
            return "Summary unavailable."

        ExplainabilityService.log_execution(
            env=self.env,
            agent=agent,
            action="summarize_lead",
            reason=f"Summarized lead {lead.name}",
            confidence=85.0,
            res_model="crm.lead",
            res_id=lead.id,
            prompt=prompt_tpl,
            provider=agent.provider_id,
            model_used=result["model"],
            tokens_in=result["tokens_in"],
            tokens_out=result["tokens_out"],
            cost=result["cost"],
        )

        return result["response"]

    def _detect_purchase_intent(self, lead, context, agent):
        """Use AI to detect purchase intent from lead context."""
        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "crm_intent_analysis")], limit=1
        )
        if not prompt_tpl:
            return "MEDIUM"

        sales_block = ""
        if context.get("sales_history"):
            sales_block = f"\nSales History:\n{context['sales_history']}\n"

        notes_block = ""
        if context.get("partner_notes"):
            notes_block = f"\nPartner Notes:\n{context['partner_notes']}\n"

        whatsapp_block = ""
        if context.get("whatsapp"):
            whatsapp_block = f"\nWhatsApp conversation:\n{context['whatsapp']}\n"

        try:
            prompt_text = prompt_tpl.template.format(
                lead_name=context["lead_name"],
                stage=context["stage"] or "New",
                messages="\n".join(context["messages"][-10:]) or "No messages",
                activities="\n".join(context["activities"][-5:]) or "No activities",
                sales_history=sales_block,
                partner_notes=notes_block,
                whatsapp=whatsapp_block,
            )
        except KeyError:
            prompt_text = prompt_tpl.template.format(
                lead_name=context["lead_name"],
                stage=context["stage"] or "New",
                messages="\n".join(context["messages"][-10:]) or "No messages",
                activities="\n".join(context["activities"][-5:]) or "No activities",
            )

        result = call_llm(self.env, agent, prompt_text, prompt_tpl, max_tokens=500)
        if not result:
            return "MEDIUM"

        intent, confidence, reason = self._parse_intent_response(result["response"])

        ExplainabilityService.log_execution(
            env=self.env,
            agent=agent,
            action="detect_purchase_intent",
            reason=reason or f"Detected purchase intent: {intent}",
            confidence=confidence,
            res_model="crm.lead",
            res_id=lead.id,
            prompt=prompt_tpl,
            provider=agent.provider_id,
            model_used=result["model"],
            tokens_in=result["tokens_in"],
            tokens_out=result["tokens_out"],
            cost=result["cost"],
        )

        return intent

    def _parse_intent_response(self, response_text):
        intent = "MEDIUM"
        confidence = 70.0
        reason = ""

        for line in response_text.split("\n"):
            line = line.strip()
            if line.upper().startswith("INTENT:"):
                val = line.split(":", 1)[1].strip().upper()
                if "HIGH" in val:
                    intent = "HIGH"
                elif "LOW" in val:
                    intent = "LOW"
                else:
                    intent = "MEDIUM"
            elif line.upper().startswith("CONFIDENCE:"):
                try:
                    confidence = float(
                        line.split(":", 1)[1].strip().replace("%", "")
                    )
                except ValueError:
                    confidence = 70.0
            elif line.upper().startswith("REASON:"):
                reason = line.split(":", 1)[1].strip()

        return intent, confidence, reason

    def _suggest_stage_change(self, lead, context, intent, agent):
        if not GovernanceService.check_permission(agent, "change_stage"):
            return None

        stages = self.env["crm.stage"].search([], order="sequence")

        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "crm_stage_change")], limit=1
        )
        if not prompt_tpl or not stages:
            return None

        sales_block = ""
        if context.get("sales_history"):
            sales_block = f"\nSales History:\n{context['sales_history']}\n"

        notes_block = ""
        if context.get("partner_notes"):
            notes_block = f"\nPartner Notes:\n{context['partner_notes']}\n"

        whatsapp_block = ""
        if context.get("whatsapp"):
            whatsapp_block = f"\nWhatsApp conversation:\n{context['whatsapp']}\n"

        try:
            prompt_text = prompt_tpl.template.format(
                lead_name=context["lead_name"],
                current_stage=context["stage"] or "New",
                available_stages=", ".join(stages.mapped("name")),
                interactions="\n".join(context["messages"][-5:] or ["No recent interactions"]),
                purchase_intent=intent or "UNKNOWN",
                sales_history=sales_block,
                partner_notes=notes_block,
                whatsapp=whatsapp_block,
            )
        except KeyError:
            prompt_text = prompt_tpl.template.format(
                lead_name=context["lead_name"],
                current_stage=context["stage"] or "New",
                available_stages=", ".join(stages.mapped("name")),
                interactions="\n".join(context["messages"][-5:] or ["No recent interactions"]),
                purchase_intent=intent or "UNKNOWN",
            )

        result = call_llm(self.env, agent, prompt_text, prompt_tpl)
        if not result:
            return None

        stage_name, confidence, reason = self._parse_stage_response(
            result["response"], stages
        )

        target_stage = None
        for s in stages:
            if s.name.upper().strip() == stage_name.upper().strip():
                target_stage = s
                break
        if not target_stage:
            matching = stages.filtered(
                lambda s: stage_name.upper() in s.name.upper()
            )
            if matching:
                target_stage = matching[0]

        if not target_stage:
            return None

        ExplainabilityService.log_execution(
            env=self.env,
            agent=agent,
            action="suggest_stage_change",
            reason=reason or "AI suggested stage change",
            confidence=confidence or 70.0,
            res_model="crm.lead",
            res_id=lead.id,
            prompt=prompt_tpl,
            provider=agent.provider_id,
            model_used=result["model"],
            tokens_in=result["tokens_in"],
            tokens_out=result["tokens_out"],
            cost=result["cost"],
        )

        return {
            "stage": target_stage,
            "confidence": confidence or 70.0,
            "reason": reason or "AI analysis",
        }

    def _parse_stage_response(self, response_text, stages):
        stage_name = ""
        confidence = 70.0
        reason = ""

        for line in response_text.split("\n"):
            line = line.strip()
            if line.upper().startswith("STAGE:"):
                stage_name = line.split(":", 1)[1].strip()
            elif line.upper().startswith("CONFIDENCE:"):
                try:
                    confidence = float(
                        line.split(":", 1)[1].strip().replace("%", "")
                    )
                except ValueError:
                    confidence = 70.0
            elif line.upper().startswith("REASON:"):
                reason = line.split(":", 1)[1].strip()

        return stage_name, confidence, reason

    def _apply_stage_change(self, lead, suggestion, agent):
        if not GovernanceService.check_permission(agent, "change_stage"):
            return

        lead.write({"stage_id": suggestion["stage"].id})

        body = (
            f"AI CRM Agent cambió la etapa a: {suggestion['stage'].name}\n"
            f"Motivo: {suggestion['reason']}\n"
            f"Confianza: {suggestion['confidence']}%"
        )
        lead.message_post(body=body, message_type="comment")

        self._trigger_whatsapp(lead, suggestion["stage"])

    def _trigger_whatsapp(self, lead, stage):
        """Send WhatsApp template if ai_whatsapp module is installed."""
        try:
            if hasattr(lead, "action_send_whatsapp_template"):
                lead.action_send_whatsapp_template(stage)
        except Exception as e:
            _logger.debug("WhatsApp trigger skipped: %s", e)

    def _decide_next_actions(self, lead, agent, intent, suggestion):
        """Decide what actions to take based on intent level."""
        has_pending = lead._has_pending_activities()

        if intent == "HIGH":
            if not has_pending:
                self._schedule_follow_up(lead, agent, intent)
                self._create_empty_quotation(lead, agent)
            else:
                self._notify_human(
                    lead, agent, intent, suggestion,
                    "Intención alta pero existen actividades pendientes. Revisión manual necesaria."
                )
        elif intent == "MEDIUM":
            if not has_pending:
                self._schedule_follow_up(lead, agent, intent)
            else:
                self._notify_human(
                    lead, agent, intent, suggestion,
                    "Intención media con actividades pendientes. Hacer seguimiento."
                )

    def _schedule_follow_up(self, lead, agent, intent):
        if not GovernanceService.check_permission(agent, "create_activity"):
            return

        call_type = self.env.ref("mail.mail_activity_data_call", raise_if_not_found=False)
        if not call_type:
            return

        crm_model = self.env["ir.model"].sudo().search([("model", "=", "crm.lead")], limit=1)
        if not crm_model:
            return

        self.env["mail.activity"].create({
            "activity_type_id": call_type.id,
            "res_model_id": crm_model.id,
            "res_id": lead.id,
            "user_id": lead.user_id.id or self.env.user.id,
            "summary": "Llamada de seguimiento (programada por IA)",
            "note": (
                f"Programada por AI CRM Agent según análisis de intención de compra.\n"
                f"Intención: {intent}\n"
                f"Oportunidad: {lead.name}"
            ),
            "date_deadline": fields.Date.today(),
        })

        ExplainabilityService.log_execution(
            env=self.env,
            agent=agent,
            action="create_activity",
            reason=f"Scheduled follow-up call for lead {lead.name} (intent: {intent})",
            confidence=80.0,
            res_model="crm.lead",
            res_id=lead.id,
            provider=agent.provider_id,
        )

    def _create_empty_quotation(self, lead, agent):
        if "sale.order" not in self.env:
            _logger.info("sale module not available. Skipping quotation creation.")
            return

        if not GovernanceService.check_permission(agent, "create_quotation"):
            return

        try:
            order = self.env["sale.order"].create({
                "partner_id": lead.partner_id.id if lead.partner_id else False,
                "opportunity_id": lead.id,
                "state": "draft",
            })

            lead.message_post(
                body=(
                    f"AI CRM Agent creó una cotización vacía: {order.name}.\n"
                    f"Completá con los productos solicitados por el cliente."
                ),
                message_type="comment",
            )

            ExplainabilityService.log_execution(
                env=self.env,
                agent=agent,
                action="create_quotation",
                reason=f"Created empty quotation for lead {lead.name} (purchase intent: high)",
                confidence=85.0,
                res_model="sale.order",
                res_id=order.id,
                provider=agent.provider_id,
            )

            _logger.info("Quotation %s created for lead %s", order.name, lead.name)

            try:
                self.env["ai.crm.sales.history.service"].enrich_lead_with_history(lead)
            except Exception as e:
                _logger.debug("Sales history enrichment skipped: %s", e)

        except Exception as e:
            _logger.warning("Could not create quotation for lead %s: %s", lead.name, e)

    def _notify_human(self, lead, agent, intent, suggestion, message):
        body = (
            f"AI CRM Agent requiere atención.\n"
            f"Intención de compra: {intent}\n"
            f"{message}\n"
        )
        if suggestion:
            body += (
                f"Etapa sugerida: {suggestion['stage'].name}\n"
                f"Motivo: {suggestion['reason']}\n"
                f"Confianza: {suggestion['confidence']}%"
            )
        lead.message_post(body=body, message_type="comment")

    def _get_or_create_memory(self, lead):
        partner = lead.partner_id
        if not partner:
            return None
        memory = self.env["ai.memory"].search([
            ("partner_id", "=", partner.id),
        ], limit=1)
        if memory:
            return memory
        return self.env["ai.memory"].create({
            "partner_id": partner.id,
            "summary": "",
            "key_facts": "",
            "last_interaction": fields.Datetime.now(),
        })

    def _update_memory(self, lead, agent, memory, summary):
        if not memory:
            return
        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "memory_update")], limit=1
        )
        if not prompt_tpl:
            memory.write({
                "summary": summary[:500] or memory.summary,
                "last_interaction": fields.Datetime.now(),
            })
            if agent:
                memory.write({"agent_ids": [(4, agent.id)]})
            return

        new_interaction = (
            f"Lead {lead.name} analyzed. Stage: {lead.stage_id.name or 'New'}. "
            f"Intent: {lead.ai_purchase_intent or 'Unknown'}. "
            f"Summary: {summary[:300]}"
        )

        try:
            prompt_text = prompt_tpl.template.format(
                partner_name=lead.partner_id.name or lead.partner_name or "",
                current_summary=memory.summary or "No previous summary",
                current_key_facts=memory.key_facts or "No previous facts",
                new_interaction=new_interaction,
            )
        except KeyError:
            memory.write({
                "summary": summary[:500] or memory.summary,
                "last_interaction": fields.Datetime.now(),
            })
            return

        result = call_llm(self.env, agent, prompt_text, prompt_tpl, max_tokens=500)
        if result and result["response"]:
            lines = result["response"].split("\n")
            new_summary = ""
            new_facts = ""
            current_section = None
            for line in lines:
                line = line.strip()
                if "UPDATED SUMMARY" in line.upper() or "1." in line[:3]:
                    current_section = "summary"
                    continue
                elif "KEY FACTS" in line.upper() or "2." in line[:3]:
                    current_section = "facts"
                    continue
                elif "CHANGES" in line.upper() or "3." in line[:3]:
                    current_section = None
                    continue
                if current_section == "summary":
                    new_summary += line + "\n"
                elif current_section == "facts":
                    new_facts += line + "\n"

            vals = {
                "summary": (new_summary or result["response"][:500]).strip(),
                "key_facts": new_facts.strip() or memory.key_facts,
                "last_interaction": fields.Datetime.now(),
            }
            if agent:
                vals["agent_ids"] = [(4, agent.id)]
            memory.write(vals)
