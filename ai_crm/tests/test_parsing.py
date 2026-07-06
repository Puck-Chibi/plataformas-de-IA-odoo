from odoo.tests.common import TransactionCase, tagged


@tagged("standard", "ai_agents", "parsing")
class TestParsing(TransactionCase):
    """Test AI response parsing functions."""

    def test_parse_intent_response_high(self):
        """Parse intent HIGH correctly."""
        from odoo.addons.ai_crm.services.crm_agent_service import CRMAgentService
        service = CRMAgentService()
        response = "INTENT: HIGH\nCONFIDENCE: 85%\nREASON: Customer asked for a quote"
        intent, confidence, reason = service._parse_intent_response(response)
        self.assertEqual(intent, "HIGH")
        self.assertEqual(confidence, 85.0)
        self.assertEqual(reason, "Customer asked for a quote")

    def test_parse_intent_response_medium(self):
        """Parse intent MEDIUM correctly."""
        from odoo.addons.ai_crm.services.crm_agent_service import CRMAgentService
        service = CRMAgentService()
        response = "INTENT: MEDIUM\nCONFIDENCE: 60%\nREASON: Customer asked product questions"
        intent, confidence, reason = service._parse_intent_response(response)
        self.assertEqual(intent, "MEDIUM")
        self.assertEqual(confidence, 60.0)
        self.assertEqual(reason, "Customer asked product questions")

    def test_parse_intent_response_low(self):
        """Parse intent LOW correctly."""
        from odoo.addons.ai_crm.services.crm_agent_service import CRMAgentService
        service = CRMAgentService()
        response = "INTENT: LOW\nCONFIDENCE: 20%\nREASON: Generic inquiry"
        intent, confidence, reason = service._parse_intent_response(response)
        self.assertEqual(intent, "LOW")
        self.assertEqual(confidence, 20.0)
        self.assertEqual(reason, "Generic inquiry")

    def test_parse_intent_response_default_medium(self):
        """Unknown intent defaults to MEDIUM."""
        from odoo.addons.ai_crm.services.crm_agent_service import CRMAgentService
        service = CRMAgentService()
        response = "INTENT: UNKNOWN\nCONFIDENCE: 50%\nREASON: Test"
        intent, confidence, reason = service._parse_intent_response(response)
        self.assertEqual(intent, "MEDIUM")
        self.assertEqual(confidence, 50.0)

    def test_parse_intent_response_no_lines(self):
        """Empty response must not crash and return defaults."""
        from odoo.addons.ai_crm.services.crm_agent_service import CRMAgentService
        service = CRMAgentService()
        intent, confidence, reason = service._parse_intent_response("")
        self.assertEqual(intent, "MEDIUM")
        self.assertEqual(confidence, 70.0)
        self.assertEqual(reason, "")

    def test_parse_stage_response(self):
        """Parse stage name from AI response."""
        from odoo.addons.ai_crm.services.crm_agent_service import CRMAgentService
        service = CRMAgentService()
        stages = self.env["crm.stage"]
        response = "STAGE: Qualified\nCONFIDENCE: 75%\nREASON: Lead is engaged"
        stage_name, confidence, reason = service._parse_stage_response(response, stages)
        self.assertEqual(stage_name, "Qualified")
        self.assertEqual(confidence, 75.0)
        self.assertEqual(reason, "Lead is engaged")

    def test_parse_stage_response_no_stage(self):
        """Missing STAGE line must return empty name."""
        from odoo.addons.ai_crm.services.crm_agent_service import CRMAgentService
        service = CRMAgentService()
        stages = self.env["crm.stage"]
        stage_name, confidence, reason = service._parse_stage_response(
            "CONFIDENCE: 50%\nREASON: Test", stages
        )
        self.assertEqual(stage_name, "")
