import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class AIDashboard(models.TransientModel):
    _name = "ai.dashboard"
    _description = "AI Dashboard"

    name = fields.Char(string="Name", default="AI Dashboard")

    # Agent stats
    total_agents = fields.Integer(string="Total Agents", readonly=True)
    total_active_agents = fields.Integer(string="Active Agents", readonly=True)

    # Execution stats (today)
    today_executions = fields.Integer(string="Executions Today", readonly=True)
    today_successful = fields.Integer(string="Successful Today", readonly=True)
    today_failed = fields.Integer(string="Failed Today", readonly=True)
    avg_confidence = fields.Float(string="Avg Confidence (%)", readonly=True)

    # Totals
    total_executions = fields.Integer(string="Total Executions", readonly=True)
    total_errors = fields.Integer(string="Total Errors", readonly=True)
    total_cost = fields.Float(string="Total Cost", readonly=True)

    # Token & cost today
    today_tokens_in = fields.Integer(string="Tokens In Today", readonly=True)
    today_tokens_out = fields.Integer(string="Tokens Out Today", readonly=True)
    today_total_tokens = fields.Integer(string="Total Tokens Today", readonly=True)
    today_cost = fields.Float(string="Cost Today", readonly=True)

    # CRM stats
    total_leads_created = fields.Integer(string="Leads Created by AI", readonly=True)
    high_intent_leads = fields.Integer(string="High Intent Leads", readonly=True)

    # WhatsApp stats
    wa_conversations = fields.Integer(string="WA Conversations", readonly=True)
    wa_messages_sent = fields.Integer(string="WA Messages Sent", readonly=True)

    # Provider breakdown
    provider_summary = fields.Text(string="Cost by Provider", readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        data = self._compute_stats()
        res.update(data)
        return res

    def _compute_stats(self):
        data = {}

        Agent = self.env["ai.agent"]
        Execution = self.env["ai.execution"]
        ProviderLog = self.env["ai.provider.log"]

        today_start = fields.Datetime.now().replace(hour=0, minute=0, second=0)

        data["total_agents"] = Agent.search_count([])
        data["total_active_agents"] = Agent.search_count([("active", "=", True)])

        data["total_executions"] = Execution.search_count([])
        data["total_errors"] = Execution.search_count([("success", "=", False)])

        today_execs = Execution.search([("create_date", ">=", today_start)])
        data["today_executions"] = len(today_execs)
        data["today_successful"] = len(today_execs.filtered(lambda e: e.success))
        data["today_failed"] = len(today_execs.filtered(lambda e: not e.success))
        data["avg_confidence"] = (
            sum(today_execs.mapped("confidence") or [0]) / max(len(today_execs), 1)
        )

        all_logs = ProviderLog.search([])
        data["total_cost"] = sum(all_logs.mapped("cost") or [0])

        today_logs = ProviderLog.search([("date", ">=", today_start)])
        data["today_tokens_in"] = sum(today_logs.mapped("tokens_in") or [0])
        data["today_tokens_out"] = sum(today_logs.mapped("tokens_out") or [0])
        data["today_total_tokens"] = data["today_tokens_in"] + data["today_tokens_out"]
        data["today_cost"] = sum(today_logs.mapped("cost") or [0])

        provider_lines = []
        providers = self.env["ai.provider"].search([])
        for p in providers:
            p_logs = all_logs.filtered(lambda l, pid=p.id: l.provider_id.id == pid)
            if p_logs:
                p_cost = sum(p_logs.mapped("cost") or [0])
                p_tokens = sum(p_logs.mapped("total_tokens") or [0])
                provider_lines.append(f"{p.name}: {p_tokens} tokens, ${p_cost:.4f}")
        data["provider_summary"] = "\n".join(provider_lines) if provider_lines else "No data yet"

        try:
            Lead = self.env["crm.lead"]
            data["total_leads_created"] = Lead.search_count([
                ("description", "like", "Lead created automatically by"),
            ])
            data["high_intent_leads"] = Lead.search_count([
                ("ai_purchase_intent", "=", "HIGH"),
            ])
        except Exception:
            data["total_leads_created"] = 0
            data["high_intent_leads"] = 0

        try:
            WaConv = self.env["ai.whatsapp.conversation"]
            WaMsg = self.env["ai.whatsapp.message"]
            data["wa_conversations"] = WaConv.search_count([])
            data["wa_messages_sent"] = WaMsg.search_count([
                ("direction", "=", "outgoing"),
            ])
        except Exception:
            data["wa_conversations"] = 0
            data["wa_messages_sent"] = 0

        return data

    def action_refresh(self):
        self.ensure_one()
        new = self.env["ai.dashboard"].create({})
        return {
            "type": "ir.actions.act_window",
            "res_model": "ai.dashboard",
            "view_mode": "form",
            "target": "current",
            "res_id": new.id,
        }
