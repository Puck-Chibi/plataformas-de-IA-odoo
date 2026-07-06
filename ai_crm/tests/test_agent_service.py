from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("standard", "ai_agents", "crm_agent")
class TestCRMAgentService(TransactionCase):
    """Test CRM Agent service flows."""

    def test_get_crm_agent_no_config(self):
        """_get_crm_agent must return None when no agent configured."""
        service = self.env["ai.crm.agent.service"]
        agent = service._get_crm_agent()
        self.assertFalse(agent)

    def test_raise_if_no_agent(self):
        """_raise_if_no_agent must raise UserError for None agent."""
        service = self.env["ai.crm.agent.service"]
        with self.assertRaises(UserError):
            service._raise_if_no_agent(None)

    def test_raise_if_no_agent_passes(self):
        """_raise_if_no_agent must not raise for valid agent."""
        agent = self.env["ai.agent"].create({
            "name": "Valid Agent",
            "technical_name": "valid_agent",
            "model": "gpt-4o",
        })
        service = self.env["ai.crm.agent.service"]
        service._raise_if_no_agent(agent)

    def test_has_pending_activities_none(self):
        """_has_pending_activities must return False when no activities."""
        lead = self.env["crm.lead"].create({
            "name": "Test Lead - No Activities",
        })
        self.assertFalse(lead._has_pending_activities())
