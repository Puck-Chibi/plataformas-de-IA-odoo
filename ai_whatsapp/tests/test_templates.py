from odoo.tests.common import TransactionCase, tagged


@tagged("standard", "ai_agents", "templates")
class TestWhatsAppTemplates(TransactionCase):
    """Test WhatsApp template selection and filling."""

    def setUp(self):
        super().setUp()
        self.stage_new = self.env.ref("crm.stage_lead1")
        self.stage_qualified = self.env.ref("crm.stage_lead2")
        self.template = self.env["ai.whatsapp.template"].create({
            "name": "Test Template",
            "technical_name": "test_template",
            "stage_id": self.stage_new.id,
            "template_body": "Hola {partner_name}, gracias por tu interés en {lead_name}.",
            "language": "es",
            "category": "marketing",
            "is_active": True,
        })

    def test_template_by_stage(self):
        """Template search by stage must find the correct template."""
        template = self.env["ai.whatsapp.template"].search([
            ("stage_id", "=", self.stage_new.id),
            ("is_active", "=", True),
        ], limit=1)
        self.assertTrue(template)
        self.assertEqual(template.id, self.template.id)

    def test_template_by_stage_no_match(self):
        """Template search by stage with no match must return empty."""
        template = self.env["ai.whatsapp.template"].search([
            ("stage_id", "=", self.stage_qualified.id),
            ("is_active", "=", True),
        ], limit=1)
        self.assertFalse(template)

    def test_fill_template_body(self):
        """Template body placeholders must be replaced correctly."""
        partner = self.env["res.partner"].create({
            "name": "Test Partner",
            "phone": "+1234567890",
        })
        lead = self.env["crm.lead"].create({
            "name": "Test Lead",
            "partner_id": partner.id,
        })
        service = self.env["ai.whatsapp.service"]
        body = service._fill_template_body(
            self.template.template_body, lead, partner
        )
        self.assertIn("Test Partner", body)
        self.assertIn("Test Lead", body)
        self.assertNotIn("{partner_name}", body)
        self.assertNotIn("{lead_name}", body)
