from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("standard", "ai_agents", "governance")
class TestGovernance(TransactionCase):
    """Test the governance/permissions service."""

    def setUp(self):
        super().setUp()
        self.Agent = self.env["ai.agent"]
        self.Permission = self.env["ai.agent.permission"]
        self.agent = self.Agent.create({
            "name": "Test Agent",
            "technical_name": "test_agent",
            "model": "gpt-4o",
        })
        self.Permission.create({
            "agent_id": self.agent.id,
            "action": "read_partner",
            "allowed": True,
        })
        self.Permission.create({
            "agent_id": self.agent.id,
            "action": "change_stage",
            "allowed": False,
        })

    def test_check_permission_allowed(self):
        """check_permission must return True for allowed actions."""
        from odoo.addons.ai_core.services.governance_service import GovernanceService
        self.assertTrue(
            GovernanceService.check_permission(self.agent, "read_partner")
        )

    def test_check_permission_denied(self):
        """check_permission must return False for explicitly denied actions."""
        from odoo.addons.ai_core.services.governance_service import GovernanceService
        self.assertFalse(
            GovernanceService.check_permission(self.agent, "change_stage")
        )

    def test_check_permission_default_denied(self):
        """check_permission must return False for actions not configured."""
        from odoo.addons.ai_core.services.governance_service import GovernanceService
        self.assertFalse(
            GovernanceService.check_permission(self.agent, "create_invoice")
        )

    def test_assert_permission_allowed(self):
        """assert_permission must not raise for allowed actions."""
        from odoo.addons.ai_core.services.governance_service import GovernanceService
        GovernanceService.assert_permission(self.agent, "read_partner")

    def test_assert_permission_denied_raises(self):
        """assert_permission must raise UserError for denied actions."""
        from odoo.addons.ai_core.services.governance_service import GovernanceService
        with self.assertRaises(UserError):
            GovernanceService.assert_permission(self.agent, "change_stage")

    def test_get_allowed_actions(self):
        """get_allowed_actions must return only allowed actions."""
        from odoo.addons.ai_core.services.governance_service import GovernanceService
        allowed = GovernanceService.get_allowed_actions(self.agent)
        self.assertIn("read_partner", allowed)
        self.assertNotIn("change_stage", allowed)

    def test_get_blocked_actions(self):
        """get_blocked_actions must return only explicitly denied actions."""
        from odoo.addons.ai_core.services.governance_service import GovernanceService
        blocked = GovernanceService.get_blocked_actions(self.agent)
        self.assertIn("change_stage", blocked)
        self.assertNotIn("read_partner", blocked)
