import logging

from odoo.addons.ai_whatsapp.services.provider_interface import WhatsAppProviderInterface

_logger = logging.getLogger(__name__)


class TwilioWhatsAppService(WhatsAppProviderInterface):
    """Twilio WhatsApp provider implementation.
    Uses Twilio API for WhatsApp messaging.
    Requires: account_sid, auth_token, from_number in config.
    """

    def send_message(self, to_number, message_body):
        _logger.info("Twilio not configured. Simulating WhatsApp send to %s", to_number)
        return self.format_response(
            success=True,
            wa_message_id="twilio_simulated_" + to_number,
        )

    def send_template(self, to_number, template_name, parameters, language="en"):
        _logger.info(
            "Twilio not configured. Simulating template '%s' send to %s",
            template_name, to_number,
        )
        return self.format_response(
            success=True,
            wa_message_id="twilio_simulated_" + to_number,
        )
