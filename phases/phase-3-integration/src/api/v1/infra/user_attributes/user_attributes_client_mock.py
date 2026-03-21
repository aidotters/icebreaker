import time

import structlog

from src.api.v1.domain.gateways.source_gateway import SourceGateway

logger = structlog.get_logger()


class UserAttributesClientMock(SourceGateway):
    def fetch(self, acid: str) -> dict:
        start = time.perf_counter()
        result = {
            "age": 30,
            "gender": "male",
            "prefecture": "東京都",
            "interests": ["スポーツ", "音楽", "映画"],
        }
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info("user_attributes_response", source="mock", attribute_count=len(result), elapsed_ms=elapsed_ms)
        return result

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
