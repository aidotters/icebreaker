from google import genai

from src.api.v1.config import settings
from src.api.v1.infra.llm.llm_client_interface import LlmClientInterface
from src.api.v1.services.llm_client import SYSTEM_PROMPT


class LlmClientGemini(LlmClientInterface):
    def generate_messages(self, prompt: str) -> str:
        client = genai.Client(api_key=settings.google_api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=genai.types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.8,
            ),
        )
        return response.text or ""
