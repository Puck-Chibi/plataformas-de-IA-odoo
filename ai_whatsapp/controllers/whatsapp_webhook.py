import hashlib
import hmac
import json
import logging

from odoo import http
from odoo.http import request, Response

_logger = logging.getLogger(__name__)


class WhatsAppWebhook(http.Controller):

    def _get_bot_user(self):
        """Return the dedicated WhatsApp bot user (not superuser)."""
        bot = request.env["res.users"].sudo().search(
            [("login", "=", "ai_whatsapp_bot")], limit=1
        )
        if not bot:
            _logger.error(
                "WhatsApp bot user 'ai_whatsapp_bot' not found. "
                "Run module upgrade to create it."
            )
            bot = request.env.ref("base.user_root", raise_if_not_found=False)
        return bot

    def _get_env(self):
        """Return an environment using the dedicated bot user."""
        return request.env(user=self._get_bot_user()).sudo()

    def _verify_signature(self, raw_body, signature_header):
        """Verify X-Hub-Signature-256 against the app secret."""
        if not signature_header:
            _logger.warning("Missing X-Hub-Signature-256 header.")
            return False
        app_secret = request.env["ir.config_parameter"].sudo().get_param(
            "ai_whatsapp.meta_app_secret", default=""
        )
        if not app_secret:
            _logger.warning(
                "Meta App Secret not configured. "
                "Set it in Settings > AI Agents > WhatsApp Integration. "
                "Skipping signature verification."
            )
            return True
        expected = hmac.new(
            app_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        computed = f"sha256={expected}"
        result = hmac.compare_digest(computed, signature_header)
        if not result:
            _logger.warning(
                "Webhook signature mismatch. "
                "Computed: %s, Received: %s", computed, signature_header
            )
        return result

    @http.route("/whatsapp/webhook", type="http", auth="public", methods=["GET"], csrf=False)
    def verify_webhook(self, **params):
        hub_mode = params.get("hub.mode")
        hub_verify_token = params.get("hub.verify_token")
        hub_challenge = params.get("hub.challenge")

        expected_token = request.env["ir.config_parameter"].sudo().get_param(
            "ai_whatsapp.webhook_verify_token", default=""
        )

        if hub_mode == "subscribe" and hub_verify_token == expected_token:
            return Response(hub_challenge, status=200, content_type="text/plain")

        _logger.warning(
            "Webhook verification failed. "
            "Mode: %s, Token match: %s",
            hub_mode, hub_verify_token == expected_token,
        )
        return Response("Verification failed", status=403, content_type="text/plain")

    @http.route("/whatsapp/webhook", type="http", auth="public", methods=["POST"], csrf=False)
    def receive_webhook(self, **post):
        raw_body = request.httprequest.data

        # Verify Meta signature
        signature = request.httprequest.headers.get("X-Hub-Signature-256", "")
        if not self._verify_signature(raw_body, signature):
            return Response(
                json.dumps({"error": "Invalid signature"}),
                status=403,
                content_type="application/json",
            )

        try:
            data = json.loads(raw_body)
        except Exception:
            return Response(
                json.dumps({"error": "Invalid JSON"}),
                status=400,
                content_type="application/json",
            )

        try:
            self._process_entries(data)
        except Exception as e:
            _logger.error("Webhook processing error: %s", e, exc_info=True)

        return Response(
            json.dumps({"status": "ok"}),
            status=200,
            content_type="application/json",
        )

    def _process_entries(self, data):
        entries = data.get("entry", [])
        for entry in entries:
            changes = entry.get("changes", [])
            for change in changes:
                value = change.get("value", {})
                messages = value.get("messages", [])
                for msg in messages:
                    self._process_incoming(msg)

    def _process_incoming(self, msg):
        from_number = msg.get("from", "")
        msg_type = msg.get("type", "")
        text = ""
        if msg_type == "text":
            text = msg.get("text", {}).get("body", "")
        elif msg_type == "interactive":
            text = msg.get("interactive", {}).get("button_reply", {}).get("title", "")

        wa_message_id = msg.get("id", "")

        env = self._get_env()
        service = env["ai.whatsapp.service"]

        try:
            service.receive_message(
                wa_phone_number=from_number,
                content=text,
                wa_message_id=wa_message_id,
            )

            partner = env["res.partner"].search([
                "|",
                ("phone", "=", from_number),
                ("mobile", "=", from_number),
            ], limit=1)

            if partner:
                lead = env["crm.lead"].search([
                    ("partner_id", "=", partner.id),
                ], limit=1)

                if lead:
                    intent, confidence, reason = service.analyze_reply_intent(
                        text, lead, partner
                    )

                    if intent in ("HIGH", "MEDIUM") and confidence >= 50:
                        lead.message_post(
                            body=(
                                "<b>AI detected purchase interest in WhatsApp reply</b><br/>"
                                f"Intent: {intent}<br/>"
                                f"Confidence: {confidence}%<br/>"
                                f"Reason: {reason}<br/>"
                                f"Message: {text}<br/>"
                                "<i>Human review recommended.</i>"
                            ),
                            message_type="comment",
                        )

                        calificando = env["crm.stage"].search([
                            ("name", "ilike", "calificando"),
                        ], limit=1)
                        if calificando:
                            lead.write({"stage_id": calificando.id})
        except Exception as e:
            _logger.error(
                "Failed to process incoming message %s from %s: %s",
                wa_message_id, from_number, e,
            )
