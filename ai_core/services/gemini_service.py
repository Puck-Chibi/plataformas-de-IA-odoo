import logging

from odoo import _
from odoo.exceptions import UserError

from odoo.addons.ai_core.services.provider_interface import AIProviderInterface

_logger = logging.getLogger(__name__)

try:
    import google.generativeai as genai
except ImportError:
    genai = None


class GeminiService(AIProviderInterface):
    """Google Gemini provider implementation."""

    def _check_genai(self):
        if genai is None:
            raise UserError(
                _("Python package 'google-generativeai' is not installed. "
                  "Run: pip install google-generativeai")
            )
        if not self.api_key:
            raise UserError(
                _("Gemini provider '%s' has no API key configured. "
                  "Set the API key in the provider configuration.")
                % self.provider.name
            )

    def chat(self, prompt, system_prompt=None, temperature=0.7, max_tokens=1000):
        self._check_genai()
        try:
            genai.configure(api_key=self.api_key)
            model = genai.GenerativeModel(
                self.default_model or "gemini-2.0-flash",
                system_instruction=system_prompt,
            )
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                ),
            )
            return self.format_response(
                response_text=response.text,
                tokens_in=response.usage_metadata.prompt_token_count if response.usage_metadata else 0,
                tokens_out=response.usage_metadata.candidates_token_count if response.usage_metadata else 0,
                model=self.default_model or "gemini-2.0-flash",
            )
        except UserError:
            raise
        except Exception as e:
            raise UserError(
                _("Gemini API call failed for provider '%s': %s")
                % (self.provider.name, e)
            )

    def embed(self, text):
        self._check_genai()
        try:
            genai.configure(api_key=self.api_key)
            result = genai.embed_content(
                model="models/embedding-001",
                content=text,
            )
            return result["embedding"]
        except UserError:
            raise
        except Exception as e:
            raise UserError(
                _("Gemini embedding failed for provider '%s': %s")
                % (self.provider.name, e)
            )
