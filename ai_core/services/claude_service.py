import json
import logging

from odoo import _
from odoo.exceptions import UserError

from odoo.addons.ai_core.services.provider_interface import AIProviderInterface

_logger = logging.getLogger(__name__)

try:
    import httpx
except ImportError:
    httpx = None


class ClaudeService(AIProviderInterface):
    """Anthropic Claude provider implementation using HTTPX."""

    API_BASE = "https://api.anthropic.com/v1"

    def _check_httpx(self):
        if httpx is None:
            raise UserError(
                _("Python package 'httpx' is not installed. Run: pip install httpx")
            )
        if not self.api_key:
            raise UserError(
                _("Claude provider '%s' has no API key configured. "
                  "Set the API key in the provider configuration.")
                % self.provider.name
            )

    def chat(self, prompt, system_prompt=None, temperature=0.7, max_tokens=1000):
        self._check_httpx()
        try:
            headers = {
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            payload = {
                "model": self.default_model or "claude-3-5-sonnet-20241022",
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": [{"role": "user", "content": prompt}],
            }
            if system_prompt:
                payload["system"] = system_prompt

            with httpx.Client(timeout=60.0) as client:
                response = client.post(
                    f"{self.API_BASE}/messages",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                content = data.get("content", [])
                text = " ".join(
                    block["text"] for block in content if block.get("type") == "text"
                )
                usage = data.get("usage", {})
                return self.format_response(
                    response_text=text,
                    tokens_in=usage.get("input_tokens", 0),
                    tokens_out=usage.get("output_tokens", 0),
                    model=self.default_model or "claude-3-5-sonnet-20241022",
                )
        except UserError:
            raise
        except Exception as e:
            raise UserError(
                _("Claude API call failed for provider '%s': %s")
                % (self.provider.name, e)
            )

    def embed(self, text):
        raise UserError(_("Claude does not support embeddings via this interface."))
