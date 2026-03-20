import ollama

from src.api.v1.config import settings
from src.api.v1.infra.llm.llm_client_interface import LlmClientInterface
from src.api.v1.services.llm_client import SYSTEM_PROMPT


class LlmClientOllama(LlmClientInterface):
    def generate_messages(self, prompt: str) -> str:
        client = ollama.Client(host=settings.ollama_base_url)
        response = client.chat(
            model=settings.ollama_model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        return response.message.content or ""
