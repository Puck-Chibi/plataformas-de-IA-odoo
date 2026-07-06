import logging

from odoo import _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


def get_provider_service(provider):
    """Centralized provider service factory.
    Returns an instance of the appropriate AI provider service class.
    Raises UserError if provider type is unsupported.
    """
    if not provider:
        raise UserError(_("No AI provider specified."))
    ptype = provider.provider_type
    if ptype == "openai":
        from odoo.addons.ai_core.services.openai_service import OpenAIService
        return OpenAIService(provider)
    elif ptype == "gemini":
        from odoo.addons.ai_core.services.gemini_service import GeminiService
        return GeminiService(provider)
    elif ptype == "claude":
        from odoo.addons.ai_core.services.claude_service import ClaudeService
        return ClaudeService(provider)
    elif ptype == "ollama":
        from odoo.addons.ai_core.services.ollama_service import OllamaService
        return OllamaService(provider)
    elif ptype == "azure":
        from odoo.addons.ai_core.services.azure_service import AzureOpenAIService
        return AzureOpenAIService(provider)
    raise UserError(
        _("Unsupported AI provider type '%s' for provider '%s'.")
        % (ptype, provider.name)
    )


def call_llm(env, agent, prompt_text, prompt_tpl=None, max_tokens=1000):
    """Centralized LLM call. Handles provider resolution,
    calling chat, and logging.
    Returns dict with response, tokens_in, tokens_out, model, cost.
    Raises UserError on any failure.
    """
    if not agent:
        raise UserError(_("No AI agent specified for LLM call."))
    if not agent.provider_id:
        raise UserError(
            _("AI agent '%s' has no provider configured. "
              "Assign a provider in the agent configuration.")
            % agent.name
        )
    service = get_provider_service(agent.provider_id)
    try:
        return service.chat(
            prompt=prompt_text,
            system_prompt=agent.system_prompt,
            temperature=agent.temperature or 0.3,
            max_tokens=max_tokens,
        )
    except UserError:
        raise
    except Exception as e:
        raise UserError(
            _("LLM call failed for agent '%s': %s") % (agent.name, e)
        )


def fill_prompt(template_text, **kwargs):
    """Safely fill a prompt template with keyword arguments.
    Returns the formatted string, or the original template if formatting fails.
    """
    try:
        return template_text.format(**kwargs)
    except KeyError:
        return template_text
