import logging
from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AiBatchLeadWizard(models.TransientModel):
    _name = "ai.batch.lead.wizard"
    _description = "Batch Lead Creator Wizard"

    limit_partners = fields.Integer(
        string="Contact Limit",
        default=0,
        help="Set to 0 for no limit (process all contacts). Use a small number like 10 for testing.",
    )
    partner_ids = fields.Many2many(
        "res.partner", string="Specific Contacts",
        help="Leave empty to process all contacts. Select specific contacts to process only those.",
    )
    result_summary = fields.Text(
        string="Result", readonly=True,
    )
    state = fields.Selection(
        [("choose", "choose"), ("done", "done")],
        default="choose",
    )

    def action_process(self):
        self.ensure_one()
        service = self.env["ai.crm.batch.lead.service"]

        if self.partner_ids:
            stats = self._process_specific(service)
        else:
            stats = service.batch_process(limit=self.limit_partners)

        self.write({
            "state": "done",
            "result_summary": self._format_summary(stats),
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "ai.batch.lead.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _process_specific(self, service):
        stats = {"total": 0, "skipped_no_history": 0, "created": 0, "enriched": 0, "errors": 0}
        agent = service._get_crm_agent()
        if not agent:
            raise UserError("No CRM agent configured.")

        for partner in self.partner_ids:
            stats["total"] += 1
            try:
                service._process_partner(partner, agent, stats)
            except Exception:
                stats["errors"] += 1
        return stats

    def _format_summary(self, stats):
        return (
            f"=== Batch Lead Creation Complete ===\n\n"
            f"Total contacts processed: {stats['total']}\n"
            f"Skipped (no history): {stats['skipped_no_history']}\n"
            f"Leads created: {stats['created']}\n"
            f"Leads enriched: {stats['enriched']}\n"
            f"Errors: {stats['errors']}\n"
        )
