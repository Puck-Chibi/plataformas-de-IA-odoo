from odoo.tests.common import TransactionCase, tagged


@tagged("standard", "ai_agents", "explainability")
class TestExplainability(TransactionCase):
    """Test the explainability and execution logging service."""

    def setUp(self):
        super().setUp()
        self.agent = self.env["ai.agent"].create({
            "name": "Test Agent",
            "technical_name": "test_agent_explain",
            "model": "gpt-4o",
        })

    def test_build_explanation(self):
        """build_explanation must return a formatted string."""
        from odoo.addons.ai_core.services.explainability_service import ExplainabilityService
        explanation = ExplainabilityService.build_explanation(
            self.agent, "test_action", "Testing", 85.5
        )
        self.assertIn("Test Agent", explanation)
        self.assertIn("test_action", explanation)
        self.assertIn("85.5", explanation)

    def test_log_execution_creates_record(self):
        """log_execution must create ai.execution record."""
        from odoo.addons.ai_core.services.explainability_service import ExplainabilityService
        execution = ExplainabilityService.log_execution(
            env=self.env,
            agent=self.agent,
            action="test_action",
            reason="Unit test",
            confidence=90.0,
        )
        self.assertTrue(execution)
        self.assertEqual(execution.agent_id.id, self.agent.id)
        self.assertEqual(execution.action, "test_action")
        self.assertEqual(execution.confidence, 90.0)
