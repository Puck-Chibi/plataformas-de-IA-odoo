import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class SalesHistoryService(models.AbstractModel):
    _name = "ai.crm.sales.history.service"
    _description = "Sales History Service"

    def get_sales_summary(self, partner):
        """Gather structured sales history for a partner across all modules."""
        result = {
            "quotations": [],
            "sales_orders": [],
            "other_orders": [],
            "invoices": [],
            "opportunities": [],
            "summary_text": "",
            "has_history": False,
        }
        if not partner:
            return result

        self._get_orders(partner, result)
        self._get_invoices(partner, result)
        self._get_opportunities(partner, result)
        result["summary_text"] = self._format_summary(result)
        result["has_history"] = bool(
            result["quotations"] or result["sales_orders"]
            or result["other_orders"] or result["invoices"]
            or result["opportunities"]
        )
        return result

    def _get_orders(self, partner, result):
        if "sale.order" not in self.env:
            return
        orders = self.env["sale.order"].sudo().search([
            ("partner_id", "=", partner.id),
        ], order="date_order desc", limit=50)

        state_map = {
            "draft": "Quotation",
            "sent": "Quotation Sent",
            "sale": "Sales Order",
            "done": "Completed",
            "cancel": "Cancelled",
        }
        for o in orders:
            entry = {
                "name": o.name,
                "date": o.date_order or o.create_date,
                "state": o.state,
                "amount": o.amount_untaxed or 0,
                "label": state_map.get(o.state, o.state),
            }
            if o.state == "draft":
                result["quotations"].append(entry)
            elif o.state in ("sale", "done"):
                result["sales_orders"].append(entry)
            else:
                result["other_orders"].append(entry)

    def _get_invoices(self, partner, result):
        if "account.move" not in self.env:
            return
        moves = self.env["account.move"].sudo().search([
            ("partner_id", "=", partner.id),
            ("move_type", "in", ("out_invoice", "out_refund")),
        ], order="invoice_date desc", limit=50)
        for m in moves:
            result["invoices"].append({
                "name": m.name,
                "date": m.invoice_date or m.date or m.create_date,
                "state": m.state,
                "amount": m.amount_total or 0,
                "type": m.move_type == "out_invoice" and "Invoice" or "Credit Note",
            })

    def _get_opportunities(self, partner, result):
        if "crm.lead" not in self.env:
            return
        leads = self.env["crm.lead"].sudo().search([
            ("partner_id", "=", partner.id),
        ], order="create_date desc", limit=50)
        for l in leads:
            result["opportunities"].append({
                "name": l.name,
                "stage": l.stage_id.name or "Unknown",
                "created": l.create_date,
                "expected_revenue": l.expected_revenue or 0,
                "won": l.stage_id.is_won if l.stage_id else False,
            })

    def _format_number(self, amount):
        return f"${amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    def _format_summary(self, data):
        lines = []

        if data["quotations"]:
            total = sum(o["amount"] for o in data["quotations"])
            n = len(data["quotations"])
            lines.append(f"Tiene {n} cotización{'' if n == 1 else 'es'} abierta{'s' if n > 1 else ''} por {self._format_number(total)}")
            for o in data["quotations"][:5]:
                d = o["date"].strftime("%d/%m/%Y") if o["date"] else "sin fecha"
                lines.append(f"  · {o['name']} — {self._format_number(o['amount'])} ({d})")

        if data["sales_orders"]:
            total = sum(o["amount"] for o in data["sales_orders"])
            n = len(data["sales_orders"])
            lines.append(f"Tiene {n} pedido{'s' if n > 1 else ''} confirmado{'s' if n > 1 else ''} por {self._format_number(total)}")
            for o in data["sales_orders"][:5]:
                d = o["date"].strftime("%d/%m/%Y") if o["date"] else "sin fecha"
                lines.append(f"  · {o['name']} — {self._format_number(o['amount'])} ({d})")

        if data["other_orders"]:
            total = sum(o["amount"] for o in data["other_orders"])
            n = len(data["other_orders"])
            labels = ', '.join(set(o['label'] for o in data["other_orders"]))
            lines.append(f"Tiene {n} pedido{'s' if n > 1 else ''} ({labels}) por {self._format_number(total)}")

        if data["invoices"]:
            total = sum(i["amount"] for i in data["invoices"])
            n = len(data["invoices"])
            paid = sum(1 for i in data["invoices"] if i["state"] == "paid")
            lines.append(f"Tiene {n} factura{'s' if n > 1 else ''} por {self._format_number(total)} ({paid} pagada{'s' if paid != 1 else ''})")

        if data["opportunities"]:
            n = len(data["opportunities"])
            won = sum(1 for o in data["opportunities"] if o["won"])
            lines.append(f"Tiene {n} oportunidad{'es' if n > 1 else ''} previa{'s' if n > 1 else ''} en CRM ({won} ganada{'s' if won != 1 else ''})")

        if not lines:
            return "No se encontraron compras ni ventas anteriores para este contacto."

        return "Resumen de actividad comercial:\n" + "\n".join(lines)

    def enrich_lead_with_history(self, lead):
        """Post sales history to the lead's chatter and AI analysis fields."""
        partner = lead.partner_id
        if not partner:
            return

        history = self.get_sales_summary(partner)
        if not history["has_history"]:
            lead.message_post(
                body="Análisis de historial de ventas:\nNo se encontraron compras ni ventas anteriores para este contacto.",
                message_type="comment",
            )
            lead.write({"ai_sales_history": "Sin compras ni ventas anteriores."})
            return

        lead.message_post(
            body=history["summary_text"],
            message_type="comment",
        )
        lead.write({"ai_sales_history": history["summary_text"]})
