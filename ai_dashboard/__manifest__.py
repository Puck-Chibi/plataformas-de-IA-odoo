{
    "name": "AI Dashboard",
    "version": "19.0.1.0.0",
    "summary": "Dashboard for AI agents monitoring",
    "description": """
AI Dashboard
============
Monitor AI agents activity: active agents, conversations,
token consumption, cost per provider, response time,
actions executed, opportunities generated, conversions.
""",
    "author": "Tu Nombre",
    "license": "LGPL-3",
    "category": "Tools",
    "depends": [
        "ai_core",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/ai_dashboard_views.xml",
        "views/ai_dashboard_menus.xml",
    ],
    "installable": True,
    "application": True,
}
