{
    "name": "AI WhatsApp",
    "version": "19.0.1.0.0",
    "summary": "WhatsApp AI Integration for CRM",
    "description": """
AI WhatsApp
===========
WhatsApp conversations linked to CRM leads.
Template-based messaging per CRM stage.
Architecture ready for Meta Business API, Twilio, or WATI.
""",
    "author": "Tu Nombre",
    "license": "LGPL-3",
    "category": "Sales",
    "depends": [
        "ai_crm",
        "mail",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/ai_whatsapp_security.xml",
        "data/ai_whatsapp_data.xml",
        "views/ai_whatsapp_views.xml",
        "views/ai_whatsapp_menus.xml",
        "wizards/lead_recovery_wizard.xml",
    ],
    "installable": True,
    "application": True,
    "post_init_hook": "post_init_hook",
}
