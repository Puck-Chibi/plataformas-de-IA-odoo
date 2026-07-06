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


class OllamaService(AIProviderInterface):
    """Ollama local provider implementation."""

    def __init__(self, provider_record):
        super().__init__(provider_record)
        self.api_url = provider_record.api_url or "http://localhost:11434"

    def _check_ollama(self):
        if httpx is None:
            raise UserError(
                _("Python package 'httpx' is not installed. Run: pip install httpx")
            )

    def chat(self, prompt, system_prompt=None, temperature=0.7, max_tokens=1000):
        self._check_ollama()
        try:
            payload = {
                "model": self.default_model or "llama3",
                "prompt": prompt,
                "system": system_prompt or "",
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            }
            with httpx.Client(timeout=300.0) as client:
                response = client.post(
                    f"{self.api_url}/api/generate",
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                return self.format_response(
                    response_text=data.get("response", ""),
                    tokens_in=data.get("prompt_eval_count", 0),
                    tokens_out=data.get("eval_count", 0),
                    model=self.default_model or "llama3",
                )
        except UserError:
            raise
        except Exception as e:
            raise UserError(
                _("Ollama API call failed for provider '%s': %s")
                % (self.provider.name, e)
            )

    def embed(self, text):
        self._check_ollama()
        try:
            payload = {
                "model": self.default_model or "llama3",
                "prompt": text,
            }
            with httpx.Client(timeout=120.0) as client:
                response = client.post(
                    f"{self.api_url}/api/embeddings",
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                return data.get("embedding", [0.0] * 4096)
        except UserError:
            raise
        except Exception as e:
            raise UserError(
                _("Ollama embedding failed for provider '%s': %s")
                % (self.provider.name, e)
            )
