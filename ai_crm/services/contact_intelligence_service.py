import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.ai_core.services.governance_service import GovernanceService
from odoo.addons.ai_core.services.explainability_service import ExplainabilityService
from odoo.addons.ai_crm.services.common import get_provider_service, call_llm, fill_prompt

_logger = logging.getLogger(__name__)


class ContactIntelligenceService(models.AbstractModel):
    _name = "ai.crm.contact.intelligence.service"
    _description = "Contact Intelligence Service"

    def cron_batch_analysis(self):
        """Called by cron. Analyzes partners that haven't been analyzed yet."""
        partners = self.env["res.partner"].search([
            ("ai_analyzed", "=", False),
        ], limit=200)
        count = 0
        for partner in partners:
            try:
                self.analyze(partner)
                count += 1
            except Exception as e:
                _logger.error("Cron contact analysis failed for %s: %s", partner.name, e)
        _logger.info("Contact Intelligence cron analyzed %s partners", count)
        return count

    def analyze(self, partner):
        agent = self._get_contact_agent()
        if not agent:
            raise UserError(
                "No Contact Intelligence agent configured. "
                "Go to Settings > AI Agents and assign one."
            )

        memory = self._get_or_create_memory(partner)
        sales_history = self._get_sales_history(partner)

        classification = self._classify(partner, agent, memory, sales_history)

        duplicates = self._find_duplicates(partner, agent)

        self._enrich(partner, agent, memory, sales_history)

        interest = self._calculate_interest(partner, classification, agent, sales_history)

        partner.with_context(ai_no_analyze=True).write({
            "ai_interest_level": interest,
            "ai_analyzed": True,
            "ai_analysis_date": fields.Datetime.now(),
            "ai_classification": classification["classification"],
        })

        self._update_memory(partner, agent, memory, classification["classification"])

        if duplicates:
            self._notify_duplicates(partner, duplicates)

        if self._should_create_lead(interest):
            self._create_lead(partner, interest, agent, classification)

    def _get_contact_agent(self):
        agent_id = self.env["ir.config_parameter"].sudo().get_param(
            "ai_crm.contact_agent_id"
        )
        if agent_id:
            return self.env["ai.agent"].sudo().browse(int(agent_id))
        return self.env["ai.agent"].sudo().search(
            [("technical_name", "=", "contact_intelligence_agent")], limit=1
        )

    def _classify(self, partner, agent, memory=None, sales_history=""):
        prompt_tpl = self.env["ai.prompt"].search(
            [("technical_name", "=", "contact_classify")], limit=1
        )
        if not prompt_tpl:
            return {"classification": "COMPANY" if partner.company_type == "company" else "PERSON", "interest": "MEDIUM", "reason": ""}

        memory_context = ""
        if memory and memory.summary:
            memory_context = f"\nPrevious context: {memory.summary}"

        prompt_text = fill_prompt(
            prompt_tpl.template,
            partner_name=partner.name or "",
            email=partner.email or "",
            phone=partner.phone or "",
            website=partner.website or "",
            country=partner.country_id.name or "",
            sales_history=sales_history or "No hay historial de ventas previo.",
            partner_notes=partner.comment or "",
        )

        if memory_context:
            prompt_text += memory_context

        result = call_llm(self.env, agent, prompt_text, prompt_tpl)
        if not result:
            return {"classification": "COMPANY" if partner.company_type == "company" else "PERSON", "interest": "MEDIUM", "reason": ""}

        ExplainabilityService.log_execution(
            env=self.env,
            agent=agent,
            action="classify_contact",
            reason=f"Classified partner {partner.name}",
            confidence=85.0,
            res_model="res.partner",
            res_id=partner.id,
            prompt=prompt_tpl,
            provider=agent.provider_id,
            model_used=result["model"],
            tokens_in=result["tokens_in"],
            tokens_out=result["tokens_out"],
            cost=result["cost"],
        )

        return self._parse_classify_response(result["response"])

    def _parse_classify_response(self, response_text):
        classification = "PERSON"
        interest = "MEDIUM"
        reason = ""

        for line in response_text.split("\n"):
            line = line.strip()
            if line.upper().startswith("CLASSIFICATION:"):
                val = line.split(":", 1)[1].strip().upper()
                if "COMPANY" in val:
                    classification = "COMPANY"
            elif line.upper().startswith("INTEREST_LEVEL:"):
                val = line.split(":", 1)[1].strip().upper()
                if "HIGH" in val:
                    interest = "HIGH"
                elif "LOW" in val:
                    interest = "LOW"
            elif line.upper().startswith("INTEREST_REASON:"):
                reason = line.split(":", 1)[1].strip()
            elif line.upper().startswith("SALES_INSIGHT:"):
                if not reason:
                    reason = line.split(":", 1)[1].strip()

        return {
            "classification": classification,
            "interest": interest,
            "reason": reason,
        }

    def _find_duplicates(self, partner, agent):
        """Find potential duplicates using Odoo search + AI verification."""
        domain = []
        if partner.email:
            domain.append(("email", "=", partner.email))
        if partner.phone:
            domain.append(("phone", "=", partner.phone))

        if partner.name:
            parts = partner.name.split()
            for p in parts:
                if len(p) > 2:
                    domain.append(("name", "ilike", p))

        if not domain:
            return []

        if len(domain) > 1:
            domain = ["|"] * (len(domain) - 1) + domain

        potential = self.env["res.partner"].search(domain, limit=10)
        potential = potential.filtered(lambda p: p.id != partner.id)

        if not potential:
            return []

        prompt_tpl = self.env["ai.prompt"].search(
            [("technical_name", "=", "contact_duplicate_check")], limit=1
        )
        if not prompt_tpl:
            return [{"partner": p, "confidence": "possible"} for p in potential]

        duplicates_text = "\n".join([
            f"- {p.name} (Email: {p.email or 'N/A'}, Phone: {p.phone or 'N/A'})"
            for p in potential
        ])

        prompt_text = fill_prompt(
            prompt_tpl.template,
            partner_name=partner.name or "",
            email=partner.email or "",
            phone=partner.phone or "",
            website=partner.website or "",
            potential_duplicates=duplicates_text,
        )

        result = call_llm(self.env, agent, prompt_text, prompt_tpl, max_tokens=500)
        if result:
            ExplainabilityService.log_execution(
                env=self.env,
                agent=agent,
                action="check_duplicates",
                reason=f"Duplicate check for {partner.name}",
                confidence=75.0,
                res_model="res.partner",
                res_id=partner.id,
                prompt=prompt_tpl,
                provider=agent.provider_id,
                model_used=result["model"],
                tokens_in=result["tokens_in"],
                tokens_out=result["tokens_out"],
                cost=result["cost"],
            )

            response = result["response"].strip().upper()
            if response.startswith("YES"):
                return [{"partner": p, "confidence": "high"} for p in potential]

        return [{"partner": p, "confidence": "possible"} for p in potential]

    def _notify_duplicates(self, partner, duplicates):
        """Post a message about potential duplicates in the partner chatter."""
        labels = {"high": "alta", "possible": "posible", "low": "baja"}
        lines = []
        for d in duplicates:
            conf = labels.get(d.get("confidence", ""), d.get("confidence", ""))
            lines.append(f"· {d['partner'].name} (confianza: {conf})")
        body = (
            "IA detectó %s posible(s) duplicado(s):\n" % len(duplicates)
            + "\n".join(lines)
        )
        partner.message_post(body=body, message_type="comment")

    def _enrich(self, partner, agent, memory=None, sales_history=""):
        prompt_tpl = self.env["ai.prompt"].search(
            [("technical_name", "=", "contact_enrich")], limit=1
        )
        if not prompt_tpl:
            return

        known_info = partner.comment or ""
        if partner.email:
            known_info += f"\nEmail: {partner.email}"
        if partner.phone:
            known_info += f"\nPhone: {partner.phone}"
        if memory and memory.summary:
            known_info += f"\nMemoria: {memory.summary}"

        prompt_text = fill_prompt(
            prompt_tpl.template,
            partner_name=partner.name or "",
            website=partner.website or "",
            phone=partner.phone or "",
            known_info=known_info.strip(),
            sales_history=sales_history or "No hay historial de ventas previo.",
        )

        result = call_llm(self.env, agent, prompt_text, prompt_tpl)
        if not result:
            return

        ExplainabilityService.log_execution(
            env=self.env,
            agent=agent,
            action="enrich_contact",
            reason=f"Enriched partner {partner.name}",
            confidence=75.0,
            res_model="res.partner",
            res_id=partner.id,
            prompt=prompt_tpl,
            provider=agent.provider_id,
            model_used=result["model"],
            tokens_in=result["tokens_in"],
            tokens_out=result["tokens_out"],
            cost=result["cost"],
        )

        self._apply_enrichment(partner, result["response"])

    def _apply_enrichment(self, partner, response):
        """Parse AI enrichment response and apply to partner."""
        updates = {}
        extra_notes = []

        for line in response.split("\n"):
            line = line.strip()
            if not line:
                continue

            line_upper = line.upper()
            if line_upper.startswith("INDUSTRY:") or line_upper.startswith("RUBRO:") or line_upper.startswith("SECTOR:"):
                value = line.split(":", 1)[1].strip()
                industry = self.env["res.partner.industry"].search(
                    [("name", "=ilike", value)], limit=1
                )
                if industry:
                    updates["industry_id"] = industry.id

            elif (line_upper.startswith("WEBSITE:") or line_upper.startswith("SITIO_WEB:") or line_upper.startswith("SITIO:")) and not partner.website:
                value = line.split(":", 1)[1].strip()
                if value and value not in ("N/A", "None", "NO"):
                    updates["website"] = value

            elif line_upper.startswith("COMPANY_SIZE:") or line_upper.startswith("TAMA"):
                value = line.split(":", 1)[1].strip()
                if value and value != "N/A":
                    extra_notes.append(f"Tamaño estimado: {value}")

            elif line_upper.startswith("INTEREST:") or line_upper.startswith("INTER"):
                value = line.split(":", 1)[1].strip().upper()
                if value in ("HIGH", "MEDIUM", "LOW", "ALTO", "MEDIO", "BAJO"):
                    level_map = {"HIGH": "HIGH", "ALTO": "HIGH", "MEDIUM": "MEDIUM", "MEDIO": "MEDIUM", "LOW": "LOW", "BAJO": "LOW"}
                    updates["ai_interest_level"] = level_map.get(value, "MEDIUM")

            elif line_upper.startswith("SALES_NOTES:") or line_upper.startswith("NOTAS:") or line_upper.startswith("OBSERVACION"):
                value = line.split(":", 1)[1].strip()
                if value and value != "N/A":
                    extra_notes.append(f"Observación comercial: {value}")

        if extra_notes:
            existing = partner.comment or ""
            new_note = "\n".join(extra_notes)
            if existing:
                updates["comment"] = existing + "\n--- Enriquecimiento IA ---\n" + new_note
            else:
                updates["comment"] = "Enriquecimiento IA:\n" + new_note

        if updates:
            partner.with_context(ai_no_analyze=True).write(updates)

    def _calculate_interest(self, partner, classification, agent, sales_history="", ai_interest_level=None):
        """Calculate interest level based on AI insight, sales history, and data completeness.
        classification may be a dict with 'classification'/'interest'/'reason' keys, or a legacy string."""
        if ai_interest_level is None and isinstance(classification, dict):
            ai_interest_level = classification.get("interest", "MEDIUM")

        has_sales_history = bool(
            sales_history
            and "No se encontr" not in sales_history
            and "No hay historial" not in sales_history
            and sales_history.strip()
        )

        has_notes = bool(partner.comment and partner.comment.strip())

        score = 0
        ai_map = {"HIGH": 3, "MEDIUM": 1, "LOW": 0}
        score += ai_map.get(ai_interest_level, 1)

        if isinstance(classification, dict):
            cls = classification.get("classification", "PERSON")
        else:
            cls = classification
        score += 2 if cls == "COMPANY" else 1

        if partner.website:
            score += 2
        if partner.email:
            score += 1
        if partner.phone:
            score += 1
        if partner.industry_id:
            score += 1
        if partner.city or partner.country_id:
            score += 1

        if has_sales_history:
            score += 4

        if has_notes:
            score += 3

        final = "LOW"
        if score >= 8:
            final = "HIGH"
        elif score >= 5:
            final = "MEDIUM"

        if has_sales_history and final == "LOW":
            final = "MEDIUM"

        if has_notes and final == "LOW":
            final = "MEDIUM"

        return final

    def _get_sales_history(self, partner):
        try:
            svc = self.env["ai.crm.sales.history.service"]
            history = svc.sudo().get_sales_summary(partner)
            return history.get("summary_text", "")
        except Exception as e:
            _logger.warning("_get_sales_history failed for partner %s: %s", partner.id, e, exc_info=True)
            return ""

    def _should_create_lead(self, interest):
        threshold = self.env["ir.config_parameter"].sudo().get_param(
            "ai_crm.interest_threshold", default="MEDIUM"
        )
        levels = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
        return levels.get(interest, 0) >= levels.get(threshold, 1)

    def _create_lead(self, partner, interest, agent, classification=None):
        if not GovernanceService.check_permission(agent, "create_opportunity"):
            return

        existing = self.env["crm.lead"].sudo().search([
            ("partner_id", "=", partner.id),
        ], order="create_date desc", limit=1)

        ai_reason = ""
        if classification and isinstance(classification, dict):
            ai_reason = classification.get("reason", "")

        ai_analysis = (
            f"Análisis de IA:\n"
            f"Nivel de interés: {interest}\n"
            f"Clasificación: {partner.ai_classification}\n"
        )
        if ai_reason:
            ai_analysis += f"Análisis: {ai_reason}\n"
        if partner.comment:
            ai_analysis += f"\nNotas del contacto:\n{partner.comment}\n"

        if existing:
            lead = existing
            lead.with_context(ai_no_analyze=True).write({
                "ai_purchase_intent": interest,
                "description": (
                    (lead.description or "") +
                    f"\n\nAnálisis IA ({fields.Datetime.now().strftime('%d/%m/%Y %H:%M')}):\n"
                    f"{ai_analysis}"
                ),
            })
            lead.message_post(
                body=f"Actualización IA - Interés: {interest}, Clasificación: {partner.ai_classification}",
                message_type="comment",
            )
            _logger.info(
                "Lead %s updated for partner %s with new interest %s",
                lead.name, partner.name, interest,
            )
        else:
            stage = self.env["crm.stage"].search([("sequence", "=", 1)], limit=1)
            lead = self.env["crm.lead"].with_context(ai_no_analyze=True).create({
                "name": f"{partner.name} - AI Lead",
                "partner_id": partner.id,
                "ai_purchase_intent": interest,
                "stage_id": stage.id if stage else False,
                "description": (
                    f"Lead creado automáticamente por {agent.name}.\n\n"
                    f"{ai_analysis}"
                ),
            })
            try:
                self.env["ai.crm.sales.history.service"].enrich_lead_with_history(lead)
            except Exception:
                pass
            _logger.info(
                "Lead created for partner %s (id=%s) with interest %s",
                partner.name, lead.id, interest,
            )

        ExplainabilityService.log_execution(
            env=self.env,
            agent=agent,
            action="create_opportunity",
            reason=f"{'Updated' if existing else 'Created'} lead for {partner.name} (interest: {interest})",
            confidence=80.0,
            res_model="crm.lead",
            res_id=lead.id,
            provider=agent.provider_id,
        )

    def _get_or_create_memory(self, partner):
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

    def _update_memory(self, partner, agent, memory, classification):
        prompt_tpl = self.env["ai.prompt"].search(
            [("technical_name", "=", "memory_update")], limit=1
        )
        if not prompt_tpl:
            memory.write({
                "summary": f"{classification}: {partner.name}",
                "last_interaction": fields.Datetime.now(),
            })
            if agent:
                memory.write({"agent_ids": [(4, agent.id)]})
            return

        new_interaction = (
            f"Contacto analizado. Clasificación: {classification}. "
            f"Interés: {partner.ai_interest_level}. "
            f"Sitio web: {partner.website or 'N/A'}. "
            f"Rubro: {partner.industry_id.name or 'N/A'}."
        )

        prompt_text = fill_prompt(
            prompt_tpl.template,
            partner_name=partner.name or "",
            current_summary=memory.summary or "No previous summary",
            current_key_facts=memory.key_facts or "No previous facts",
            new_interaction=new_interaction,
        )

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
                "agent_ids": [(4, agent.id)] if agent else [],
            }
            memory.write(vals)
