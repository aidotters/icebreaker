import time

import structlog
from google import genai

from src.api.v1.config import settings
from src.api.v1.infra.llm.llm_client_interface import LlmClientInterface
from src.api.v1.services.llm_client import SYSTEM_PROMPT

logger = structlog.get_logger()


class LlmClientGemini(LlmClientInterface):
    def generate_messages(self, prompt: str) -> str:
        logger.debug("llm_request", provider="gemini", model="gemini-2.5-flash", prompt=prompt)
        start = time.perf_counter()
        try:
            client = genai.Client(api_key=settings.google_api_key)
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=genai.types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.8,
                ),
            )
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            content = response.text or ""
            logger.info("llm_response", provider="gemini", elapsed_ms=elapsed_ms)
            logger.debug("llm_response_body", provider="gemini", body=content)
            return content
        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.error("llm_error", provider="gemini", exception=str(e), elapsed_ms=elapsed_ms)
            raise
