import logging

from odoo import _
from odoo.exceptions import UserError

from odoo.addons.ai_whatsapp.services.provider_interface import WhatsAppProviderInterface

_logger = logging.getLogger(__name__)

try:
    import requests
except ImportError:
    requests = None


class MetaWhatsAppService(WhatsAppProviderInterface):
    """Meta Business API provider implementation.
    Requires: phone_number_id, access_token configured in settings.
    """

    API_BASE = "https://graph.facebook.com/v21.0"

    def _check_config(self):
        if requests is None:
            raise UserError(
                _("Python package 'requests' is not installed. Run: pip install requests")
            )
        phone_number_id = self.config.get("phone_number_id")
        access_token = self.config.get("access_token")
        if not phone_number_id:
            raise UserError(
                _("Meta WhatsApp: Phone Number ID is not configured. "
                  "Set it in Settings > AI Agents > WhatsApp Integration.")
            )
        if not access_token:
            raise UserError(
                _("Meta WhatsApp: Access Token is not configured. "
                  "Set it in Settings > AI Agents > WhatsApp Integration.")
            )

    def _call_meta(self, payload):
        self._check_config()
        phone_number_id = self.config["phone_number_id"]
        access_token = self.config["access_token"]
        url = f"{self.API_BASE}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()
            data = response.json()
            return data
        except requests.RequestException as e:
            raise UserError(
                _("Meta WhatsApp API error: %s") % e
            )

    def send_message(self, to_number, message_body):
        try:
            data = self._call_meta({
                "messaging_product": "whatsapp",
                "to": to_number,
                "type": "text",
                "text": {"body": message_body},
            })
            return self.format_response(
                success=True,
                wa_message_id=data.get("messages", [{}])[0].get("id", ""),
            )
        except UserError:
            raise
        except Exception as e:
            raise UserError(_("Failed to send WhatsApp message: %s") % e)

    def send_template(self, to_number, template_name, parameters, language="en"):
        try:
            payload = {
                "messaging_product": "whatsapp",
                "to": to_number,
                "type": "template",
                "template": {
                    "name": template_name,
                    "language": {"code": language},
                },
            }
            if parameters:
                payload["template"]["components"] = [{
                    "type": "body",
                    "parameters": [{"type": "text", "text": p} for p in parameters],
                }]
            data = self._call_meta(payload)
            return self.format_response(
                success=True,
                wa_message_id=data.get("messages", [{}])[0].get("id", ""),
            )
        except UserError:
            raise
        except Exception as e:
            raise UserError(_("Failed to send WhatsApp template: %s") % e)
