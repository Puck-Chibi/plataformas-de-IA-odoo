from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("standard", "ai_agents", "common")
class TestCommon(TransactionCase):
    """Test common utility functions."""

    def test_fill_prompt_simple(self):
        """fill_prompt must replace placeholders."""
        from odoo.addons.ai_crm.services.common import fill_prompt
        result = fill_prompt("Hello {name}", name="World")
        self.assertEqual(result, "Hello World")

    def test_fill_prompt_missing_key(self):
        """fill_prompt must return original template on missing key."""
        from odoo.addons.ai_crm.services.common import fill_prompt
        result = fill_prompt("Hello {name}", other="World")
        self.assertEqual(result, "Hello {name}")

    def test_fill_prompt_no_placeholders(self):
        """fill_prompt must return text unchanged when no placeholders."""
        from odoo.addons.ai_crm.services.common import fill_prompt
        result = fill_prompt("Hello World")
        self.assertEqual(result, "Hello World")

    def test_call_llm_no_agent_raises(self):
        """call_llm must raise UserError when agent is None."""
        from odoo.addons.ai_crm.services.common import call_llm
        with self.assertRaises(UserError):
            call_llm(self.env, None, "test prompt")

    def test_call_llm_agent_no_provider_raises(self):
        """call_llm must raise UserError when agent has no provider."""
        agent = self.env["ai.agent"].create({
            "name": "Test No Provider",
            "technical_name": "test_no_provider",
            "model": "gpt-4o",
        })
        from odoo.addons.ai_crm.services.common import call_llm
        with self.assertRaises(UserError):
            call_llm(self.env, agent, "test prompt")
