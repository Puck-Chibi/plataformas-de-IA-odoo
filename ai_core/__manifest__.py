{
    "name": "AI Core",
    "version": "19.0.1.0.0",
    "summary": "Core framework for AI agents",
    "description": """
AI Core
=======
Base framework for AI Agents in Odoo.
Provides provider abstraction, agent registry with governance,
execution history with explainability, prompt library, and memory engine.
""",
    "author": "Tu Nombre",
    "license": "LGPL-3",
    "category": "Tools",
    "depends": [
        "base",
        "mail",
    ],
    "data": [
        "security/security_groups.xml",
        "security/ir.model.access.csv",
        "data/ai_prompt_defaults.xml",
        "data/ai_demo_data.xml",
        "views/ai_agent_views.xml",
        "views/ai_provider_views.xml",
        "views/ai_agent_permission_views.xml",
        "views/ai_prompt_views.xml",
        "views/ai_execution_views.xml",
        "views/ai_provider_log_views.xml",
        "views/ai_memory_views.xml",
        "views/ai_menus.xml",
    ],
    "installable": True,
    "application": True,
}
