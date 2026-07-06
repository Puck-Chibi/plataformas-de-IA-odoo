{
    "name": "AI CRM",
    "version": "19.0.1.0.0",
    "summary": "Contact Intelligence and CRM Agent",
    "description": """
AI CRM
======
Contact Intelligence: classifies contacts, enriches data, detects duplicates,
calculates interest, and auto-creates leads.

CRM Agent: reads emails/WhatsApp/notes/activities, summarizes context,
detects purchase intent, auto-changes stages, schedules calls,
creates empty quotations, and notifies humans when needed.
""",
    "author": "Tu Nombre",
    "license": "LGPL-3",
    "category": "Sales",
    "depends": [
        "ai_core",
        "crm",
        "sale",
    ],
    "external_dependencies": {
        "python": [],
    },
    "data": [
        "security/ir.model.access.csv",
        "data/ai_crm_data.xml",
        "data/ai_crm_cron.xml",
        "views/ai_crm_views.xml",
        "views/ai_crm_settings.xml",
        "views/ai_crm_menus.xml",
        "wizards/ai_batch_lead_wizard.xml",
    ],
    "installable": True,
    "application": True,
}
