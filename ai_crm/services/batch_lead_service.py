import logging
import traceback
from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class BatchLeadService(models.AbstractModel):
    _name = "ai.crm.batch.lead.service"
    _description = "Batch Lead Creator Service"

    def cron_batch_lead_creation(self):
        """Called by cron. Cross-references contacts with sales history
        and creates leads for partners with no existing open lead.
        """
        dry = self.env["ir.config_parameter"].sudo().get_param(
            "ai_crm.dry_mode", default="True"
        )
        batch_limit = int(
            self.env["ir.config_parameter"].sudo().get_param(
                "ai_crm.batch_lead_cron_limit", default=200
            )
        )
        if dry == "True":
            stats = self.dry_batch_process(limit=batch_limit)
        else:
            stats = self.batch_process(limit=batch_limit)
        _logger.info(
            "Batch lead creation cron: %d processed, %d created, %d enriched, "
            "%d skipped (no history), %d errors",
            stats["total"], stats["created"], stats["enriched"],
            stats["skipped_no_history"], stats["errors"],
        )
        return stats

    def dry_batch_process(self, limit=0):
        """Dry-run version: logs what WOULD happen without creating anything."""
        agent = self._get_crm_agent()
        partners = self.env["res.partner"].search([])
        if limit > 0:
            partners = partners[:limit]
        stats = {"total": 0, "skipped_no_history": 0, "created": 0, "enriched": 0, "errors": 0}
        stats["total"] = len(partners)
        _logger.info("=== DRY RUN: Batch Lead Creation ===")
        for partner in partners:
            history = self.env["ai.crm.sales.history.service"].get_sales_summary(partner)
            if not history["has_history"]:
                stats["skipped_no_history"] += 1
                continue
            teams = self._classify_team(partner, history, agent) if agent else []
            if not teams:
                stats["skipped_no_history"] += 1
                continue
            for team_info in teams:
                team = team_info["team"]
                existing = self._find_open_lead(partner, team)
                if existing:
                    stats["enriched"] += 1
                    _logger.info(
                        "  [ENRICH] Partner '%s' (id=%s) → lead '%s' (team=%s)",
                        partner.name, partner.id, existing.name, team.name,
                    )
                else:
                    stats["created"] += 1
                    _logger.info(
                        "  [CREATE] Partner '%s' (id=%s) → NEW lead (team=%s, reason=%s)",
                        partner.name, partner.id, team.name, team_info.get("reason", ""),
                    )
        _logger.info(
            "=== DRY RUN SUMMARY: %d total, %d created, %d enriched, %d skipped ===",
            stats["total"], stats["created"], stats["enriched"], stats["skipped_no_history"],
        )
        return stats

    def batch_process(self, limit=0):
        self = self.sudo()
        agent = self._get_crm_agent()
        if not agent:
            raise UserError("No CRM agent configured. Configure one in AI CRM settings.")

        partners = self.env["res.partner"].search([])
        if limit > 0:
            partners = partners[:limit]

        stats = {"total": 0, "skipped_no_history": 0, "created": 0, "enriched": 0, "errors": 0}
        stats["total"] = len(partners)

        for partner in partners:
            try:
                self._process_partner(partner, agent, stats)
            except Exception as e:
                stats["errors"] += 1
                _logger.error("Error processing partner %s (id=%s): %s\n%s", partner.name, partner.id, e, traceback.format_exc())

        return stats

    def _process_partner(self, partner, agent, stats):
        history = self.env["ai.crm.sales.history.service"].get_sales_summary(partner)
        if not history["has_history"]:
            stats["skipped_no_history"] += 1
            return

        teams = self._classify_team(partner, history, agent)
        if not teams:
            stats["skipped_no_history"] += 1
            return

        for team_info in teams:
            team = team_info["team"]
            existing = self._find_open_lead(partner, team)
            if existing:
                self._enrich_lead(existing, partner, history, agent, team_info)
                stats["enriched"] += 1
            else:
                self._create_lead(partner, team, history, agent, team_info)
                stats["created"] += 1

    def _classify_team(self, partner, history, agent):
        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "lead_team_classifier")], limit=1
        )
        if not prompt_tpl:
            return []

        team_names = {
            t.name.upper().strip(): t
            for t in self.env["crm.team"].search([])
        }

        ventas_team = team_names.get("VENTAS")
        fabrica_team = team_names.get("VENTAS FABRICA") or team_names.get("VENTAS FÁBRICA")
        if not ventas_team and not fabrica_team:
            _logger.warning("No CRM teams found (VENTAS / VENTAS FABRICA)")
            return []

        prompt_text = prompt_tpl.template.format(
            partner_name=partner.name or "",
            partner_type=partner.company_type or "",
            email=partner.email or "",
            phone=partner.phone or "",
            country=partner.country_id.name or "",
            industry=partner.industry_id.name or "",
            sales_history=history["summary_text"],
            partner_notes=partner.comment or "",
        )

        result = self._call_llm_safe(agent, prompt_text, prompt_tpl)
        if not result:
            return []

        response = result["response"].strip().upper()
        selected = []
        if "AMBOS" in response:
            if ventas_team:
                selected.append({"team": ventas_team, "reason": "Both teams"})
            if fabrica_team:
                selected.append({"team": fabrica_team, "reason": "Both teams"})
        elif "VENTAS_FABRICA" in response or "VENTAS FABRICA" in response or "VENTAS FÁBRICA" in response:
            if fabrica_team:
                selected.append({"team": fabrica_team, "reason": "Factory Sales"})
            elif ventas_team:
                selected.append({"team": ventas_team, "reason": "Fallback to Sales"})
        elif "VENTAS" in response:
            if ventas_team:
                selected.append({"team": ventas_team, "reason": "Sales"})
            elif fabrica_team:
                selected.append({"team": fabrica_team, "reason": "Fallback to Factory"})
        else:
            if ventas_team:
                selected.append({"team": ventas_team, "reason": "Default to Sales"})

        self._log_execution(agent, "classify_lead_team", f"Classified {partner.name} for teams", 75.0, partner)

        return selected

    def _suggest_initial_stage(self, team, partner, history, agent):
        prompt_tpl = self.env["ai.prompt"].sudo().search(
            [("technical_name", "=", "lead_initial_stage")], limit=1
        )
        stages = self.env["crm.stage"].search(
            [("team_id", "=", team.id)], order="sequence"
        )
        if not prompt_tpl or not stages:
            return stages[:1] if stages else False

        prompt_text = prompt_tpl.template.format(
            partner_name=partner.name or "",
            sales_history=history["summary_text"],
            team_name=team.name or "",
            available_stages=", ".join(stages.mapped("name")),
        )

        result = self._call_llm_safe(agent, prompt_text, prompt_tpl, max_tokens=300)
        if not result:
            return stages[:1] if stages else False

        for line in result["response"].split("\n"):
            line = line.strip()
            if line.upper().startswith("STAGE:"):
                stage_name = line.split(":", 1)[1].strip()
                for s in stages:
                    if s.name.upper().strip() == stage_name.upper().strip():
                        return s
                for s in stages:
                    if stage_name.upper() in s.name.upper():
                        return s
                break

        return stages[:1] if stages else False

    def _find_open_lead(self, partner, team):
        leads = self.env["crm.lead"].sudo().search([
            ("partner_id", "=", partner.id),
            ("team_id", "=", team.id),
        ])
        for lead in leads:
            stage = lead.stage_id
            if not stage or (not stage.is_won and not stage.is_lost):
                return lead
        return False

    def _enrich_lead(self, lead, partner, history, agent, team_info):
        body = (
            "<b>AI Batch Enrichment</b><br/>"
            f"New sales history found for {partner.name}.<br/>"
            f"{history['summary_text'].replace(chr(10), '<br/>')}"
        )
        lead.sudo().message_post(body=body, message_type="comment")
        lead.sudo().write({
            "ai_sales_history": history["summary_text"],
            "ai_last_analysis_date": fields.Datetime.now(),
        })

        intent = self._get_simple_intent(history)
        if intent:
            lead.sudo().write({"ai_purchase_intent": intent})

        self._log_execution(agent, "enrich_lead", f"Enriched lead {lead.name} for {partner.name}", 80.0, partner)

    def _create_lead(self, partner, team, history, agent, team_info):
        stage = self._suggest_initial_stage(team, partner, history, agent)
        intent = self._get_simple_intent(history)

        lead_values = {
            "name": f"{partner.name} - Seguimiento AI",
            "partner_id": partner.id,
            "team_id": team.id,
            "stage_id": stage.id if stage else False,
            "description": (
                f"Lead creado automáticamente por Batch AI Review.\n"
                f"Equipo: {team.name}\n"
                f"Razón: {team_info.get('reason', 'Sales history review')}\n"
                f"Intención de compra: {intent or 'MEDIUM'}\n\n"
                f"{history['summary_text']}"
            ),
            "ai_purchase_intent": intent or "MEDIUM",
            "ai_sales_history": history["summary_text"],
            "ai_last_analysis_date": fields.Datetime.now(),
        }

        lead = self.env["crm.lead"].sudo().with_context(ai_no_analyze=True).create(lead_values)

        lead.sudo().message_post(
            body=(
                "<b>AI Batch Lead Created</b><br/>"
                f"Lead generado automáticamente desde el historial de ventas de {partner.name}.<br/>"
                f"Equipo: {team.name}<br/>"
                f"Etapa inicial: {stage.name if stage else 'Default'}<br/>"
                f"<br/>{history['summary_text'].replace(chr(10), '<br/>')}"
            ),
            message_type="comment",
        )

        self._log_execution(agent, "create_lead", f"Created lead for {partner.name} in {team.name}", 85.0, partner)

        _logger.info("Lead created for %s (team=%s, lead_id=%s)", partner.name, team.name, lead.id)

    def _get_simple_intent(self, history):
        score = 0
        if history.get("sales_orders"):
            completed = sum(1 for o in history["sales_orders"] if o["state"] == "done")
            score += min(completed, 5)
        if history.get("quotations"):
            score += 1
        if history.get("invoices"):
            score += min(len(history["invoices"]), 3)
        if history.get("opportunities"):
            won = sum(1 for o in history["opportunities"] if o["won"])
            score += min(won, 3)

        if score >= 4:
            return "HIGH"
        elif score >= 2:
            return "MEDIUM"
        return "LOW"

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

    def _log_execution(self, agent, action, reason, confidence, partner=None):
        try:
            from odoo.addons.ai_core.services.explainability_service import ExplainabilityService
            ExplainabilityService.log_execution(
                env=self.env,
                agent=agent,
                action=action,
                reason=reason,
                confidence=confidence,
                res_model="res.partner",
                res_id=partner.id if partner else 0,
                provider=agent.provider_id,
            )
        except Exception as e:
            _logger.debug("Execution log failed: %s", e)
