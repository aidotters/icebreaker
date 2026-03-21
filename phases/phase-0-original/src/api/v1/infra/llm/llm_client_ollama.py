import time

import ollama
import structlog

from src.api.v1.config import settings
from src.api.v1.infra.llm.llm_client_interface import LlmClientInterface
from src.api.v1.services.llm_client import SYSTEM_PROMPT

logger = structlog.get_logger()


class LlmClientOllama(LlmClientInterface):
    def generate_messages(self, prompt: str) -> str:
        logger.debug("llm_request", provider="ollama", model=settings.ollama_model, prompt=prompt)
        start = time.perf_counter()
        try:
            client = ollama.Client(host=settings.ollama_base_url)
            response = client.chat(
                model=settings.ollama_model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            )
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            content = response.message.content or ""
            logger.info("llm_response", provider="ollama", elapsed_ms=elapsed_ms)
            logger.debug("llm_response_body", provider="ollama", body=content)
            return content
        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.error("llm_error", provider="ollama", exception=str(e), elapsed_ms=elapsed_ms)
            raise
