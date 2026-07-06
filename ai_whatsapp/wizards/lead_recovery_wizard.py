import logging
from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class LeadRecoveryWizard(models.TransientModel):
    _name = "ai.lead.recovery.wizard"
    _description = "WhatsApp Lead Recovery Wizard"

    stage_ids = fields.Many2many(
        "crm.stage", string="Lost Stages",
        help="Leads in these stages will be considered for recovery. Leave empty to auto-detect loss stages.",
    )
    limit_partners = fields.Integer(
        string="Lead Limit", default=20,
        help="Max leads to process. Set 0 for unlimited.",
    )
    line_ids = fields.One2many(
        "ai.lead.recovery.wizard.line", "wizard_id", string="Recovery Messages",
    )
    state = fields.Selection(
        [("choose", "choose"), ("preview", "preview"), ("done", "done")],
        default="choose",
    )
    result_summary = fields.Text(string="Result", readonly=True)

    def action_generate(self):
        self.ensure_one()
        service = self.env["ai.whatsapp.lead.recovery.service"]
        candidates = service.search_candidates(
            stage_ids=self.stage_ids.ids if self.stage_ids else None,
            limit=self.limit_partners or 0,
        )

        if not candidates:
            raise UserError("No leads found matching the criteria.")

        messages = service.generate_recovery_messages(candidates)

        lines = [(5, 0, 0)]
        for m in messages:
            lines.append((0, 0, {
                "lead_id": m["lead_id"],
                "partner_name": m["partner_name"],
                "phone": m["phone"],
                "current_stage": m["stage"],
                "generated_message": m["generated_message"],
                "send": True,
            }))

        self.write({
            "line_ids": lines,
            "state": "preview",
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "ai.lead.recovery.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_send_selected(self):
        self.ensure_one()
        selected = self.line_ids.filtered("send")
        if not selected:
            raise UserError("No messages selected to send. Check at least one lead.")

        lead_ids = selected.mapped("lead_id").ids
        service = self.env["ai.whatsapp.lead.recovery.service"]
        results = service.send_messages(lead_ids)

        sent = sum(1 for r in results if r["success"])
        failed = sum(1 for r in results if not r["success"])

        self.write({
            "state": "done",
            "result_summary": (
                f"=== Recovery Messages Sent ===\n\n"
                f"Total selected: {len(results)}\n"
                f"Sent: {sent}\n"
                f"Failed: {failed}"
            ),
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "ai.lead.recovery.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class LeadRecoveryWizardLine(models.TransientModel):
    _name = "ai.lead.recovery.wizard.line"
    _description = "Recovery Wizard Line"

    wizard_id = fields.Many2one(
        "ai.lead.recovery.wizard", string="Wizard", required=True,
    )
    lead_id = fields.Many2one("crm.lead", string="Lead", required=True)
    partner_name = fields.Char(string="Contact", readonly=True)
    phone = fields.Char(string="Phone", readonly=True)
    current_stage = fields.Char(string="Current Stage", readonly=True)
    generated_message = fields.Text(string="Generated Message", readonly=True)
    send = fields.Boolean(string="Send", default=True)
