import hashlib
import hmac
import json

from odoo.tests.common import HttpCase, TransactionCase, tagged


@tagged("standard", "ai_agents", "webhook")
class TestWebhookSignature(TransactionCase):
    """Test Meta webhook signature verification."""

    def setUp(self):
        super().setUp()
        self.webhook = self.env["ir.config_parameter"].sudo()

    def _make_controller(self):
        from odoo.addons.ai_whatsapp.controllers.whatsapp_webhook import WhatsAppWebhook
        return WhatsAppWebhook()

    def test_signature_verification_valid(self):
        """Valid signature must pass verification."""
        self.webhook.set_param("ai_whatsapp.meta_app_secret", "test_secret_123")
        body = b'{"test": "data"}'
        expected = hmac.new(
            b"test_secret_123", body, hashlib.sha256
        ).hexdigest()
        signature = f"sha256={expected}"
        ctrl = self._make_controller()
        result = ctrl._verify_signature(body, signature)
        self.assertTrue(result)

    def test_signature_verification_invalid(self):
        """Invalid signature must fail verification."""
        self.webhook.set_param("ai_whatsapp.meta_app_secret", "test_secret_123")
        body = b'{"test": "data"}'
        ctrl = self._make_controller()
        result = ctrl._verify_signature(body, "sha256=invalid_signature")
        self.assertFalse(result)

    def test_signature_verification_no_secret(self):
        """Without app_secret configured, verification must be skipped (return True)."""
        self.webhook.set_param("ai_whatsapp.meta_app_secret", "")
        body = b'{"test": "data"}'
        ctrl = self._make_controller()
        result = ctrl._verify_signature(body, "sha256=anything")
        self.assertTrue(result)

    def test_signature_verification_no_header(self):
        """Missing signature header must return False."""
        self.webhook.set_param("ai_whatsapp.meta_app_secret", "test_secret")
        body = b'{"test": "data"}'
        ctrl = self._make_controller()
        result = ctrl._verify_signature(body, "")
        self.assertFalse(result)

    def test_get_bot_user_fallback(self):
        """_get_bot_user must fall back when bot user does not exist."""
        # Ensure bot user does NOT exist
        existing = self.env["res.users"].sudo().search([
            ("login", "=", "ai_whatsapp_bot")
        ])
        if existing:
            existing.unlink()
        ctrl = self._make_controller()
        bot = ctrl._get_bot_user()
        self.assertTrue(bot, "Must fallback to a valid user")
        self.assertTrue(bot.id, "Fallback user must have a valid ID")
