import time

import structlog

from src.api.v1.domain.gateways.source_gateway import SourceGateway

logger = structlog.get_logger()


class UserAttributesClientImpl(SourceGateway):
    def fetch(self, acid: str) -> dict:
        start = time.perf_counter()
        logger.info("user_attributes_request", acid=acid)
        try:
            raise NotImplementedError("Real user attributes API client is not implemented yet")
        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.error("user_attributes_error", exception=str(e), elapsed_ms=elapsed_ms)
            raise

    def parse_for_prompt(self, data: dict) -> str:
        parts = []
        parts.append("## ユーザー属性")
        parts.append(f"- 年齢: {data.get('age', '不明')}")
        parts.append(f"- 性別: {data.get('gender', '不明')}")
        parts.append(f"- 居住地: {data.get('prefecture', '不明')}")
        interests = data.get("interests", [])
        if interests:
            parts.append(f"- 趣味: {', '.join(interests)}")
        return "\n".join(parts)
