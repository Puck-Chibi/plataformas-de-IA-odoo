import logging

from odoo import _
from odoo.exceptions import UserError

from odoo.addons.ai_core.services.provider_interface import AIProviderInterface

_logger = logging.getLogger(__name__)

try:
    import openai
except ImportError:
    openai = None


class AzureOpenAIService(AIProviderInterface):
    """Azure OpenAI provider implementation."""

    def _check_azure(self):
        if openai is None:
            raise UserError(
                _("Python package 'openai' is not installed. Run: pip install openai")
            )
        if not self.api_key:
            raise UserError(
                _("Azure OpenAI provider '%s' has no API key configured.")
                % self.provider.name
            )
        if not self.api_url:
            raise UserError(
                _("Azure OpenAI provider '%s' has no API endpoint (api_url) configured.")
                % self.provider.name
            )

    def chat(self, prompt, system_prompt=None, temperature=0.7, max_tokens=1000):
        self._check_azure()
        try:
            client = openai.AzureOpenAI(
                api_key=self.api_key,
                api_version="2024-08-01-preview",
                azure_endpoint=self.api_url,
            )
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            response = client.chat.completions.create(
                model=self.default_model or "gpt-4o",
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            result = response.choices[0].message.content
            usage = response.usage
            return self.format_response(
                response_text=result,
                tokens_in=usage.prompt_tokens if usage else 0,
                tokens_out=usage.completion_tokens if usage else 0,
                model=self.default_model or "gpt-4o",
            )
        except UserError:
            raise
        except Exception as e:
            raise UserError(
                _("Azure OpenAI API call failed for provider '%s': %s")
                % (self.provider.name, e)
            )

    def embed(self, text):
        self._check_azure()
        try:
            client = openai.AzureOpenAI(
                api_key=self.api_key,
                api_version="2024-08-01-preview",
                azure_endpoint=self.api_url,
            )
            response = client.embeddings.create(
                model=self.default_model or "text-embedding-ada-002",
                input=text,
            )
            return response.data[0].embedding
        except UserError:
            raise
        except Exception as e:
            raise UserError(
                _("Azure OpenAI embedding failed for provider '%s': %s")
                % (self.provider.name, e)
            )
