from abc import ABC, abstractmethod


class WhatsAppProviderInterface(ABC):
    """Abstract interface for WhatsApp providers.
    All providers must implement send_message() and send_template().
    """

    def __init__(self, config=None):
        self.config = config or {}

    @abstractmethod
    def send_message(self, to_number, message_body):
        """Send a free-form text message.
        Returns: dict with keys: success (bool), wa_message_id (str), error (str)
        """
        pass

    @abstractmethod
    def send_template(self, to_number, template_name, parameters, language="en"):
        """Send a pre-approved template message.
        Returns: dict with keys: success (bool), wa_message_id (str), error (str)
        """
        pass

    def format_response(self, success=False, wa_message_id="", error=""):
        return {
            "success": success,
            "wa_message_id": wa_message_id,
            "error": error,
        }
