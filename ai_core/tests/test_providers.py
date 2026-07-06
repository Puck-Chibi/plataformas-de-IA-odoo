from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("standard", "ai_agents", "providers")
class TestProviders(TransactionCase):
    """Test that all provider services implement the required interface."""

    def test_provider_interface_instantiation(self):
        """All provider types must have a corresponding service class."""
        from odoo.addons.ai_crm.services.common import get_provider_service
        provider = self.env["ai.provider"].create({
            "name": "Test OpenAI",
            "technical_name": "test_openai",
            "provider_type": "openai",
            "api_key": "sk-test",
            "is_active": True,
        })
        service = get_provider_service(provider)
        self.assertTrue(hasattr(service, "chat"), "OpenAI service must have chat()")
        self.assertTrue(hasattr(service, "embed"), "OpenAI service must have embed()")

    def test_provider_unsupported_type_raises(self):
        """Unsupported provider types must raise UserError."""
        from odoo.addons.ai_crm.services.common import get_provider_service
        provider = self.env["ai.provider"].create({
            "name": "Unknown Provider",
            "technical_name": "unknown",
            "provider_type": "nonexistent",
            "is_active": True,
        })
        with self.assertRaises(UserError):
            get_provider_service(provider)

    def test_provider_none_raises(self):
        """Passing no provider must raise UserError."""
        from odoo.addons.ai_crm.services.common import get_provider_service
        with self.assertRaises(UserError):
            get_provider_service(None)
