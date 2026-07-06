from abc import ABC, abstractmethod


class AIProviderInterface(ABC):
    """Abstract interface for LLM providers.
    All providers must implement chat() and embed().
    """

    def __init__(self, provider_record):
        self.provider = provider_record
        self.api_key = provider_record.api_key
        self.api_url = provider_record.api_url
        self.default_model = provider_record.default_model

    @abstractmethod
    def chat(self, prompt, system_prompt=None, temperature=0.7, max_tokens=1000):
        """Send a chat prompt to the LLM and return the response.
        Returns: dict with keys: response (str), tokens_in (int),
                 tokens_out (int), cost (float), model (str)
        """
        pass

    @abstractmethod
    def embed(self, text):
        """Generate embeddings for the given text.
        Returns: list[float]
        """
        pass

    def format_response(self, response_text, tokens_in=0, tokens_out=0, cost=0.0, model=""):
        return {
            "response": response_text,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost": cost,
            "model": model or self.default_model or "unknown",
        }
