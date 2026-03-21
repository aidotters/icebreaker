import time

import structlog

from src.api.v1.domain.gateways.source_gateway import SourceGateway

logger = structlog.get_logger()


class LongtermMemoryClientMock(SourceGateway):
    def fetch(self, acid: str) -> dict:
        start = time.perf_counter()
        result = {
            "memories": [
                {"topic": "旅行", "content": "最近沖縄に旅行に行った"},
                {"topic": "料理", "content": "パスタを作るのが好き"},
                {"topic": "映画", "content": "最近SF映画をよく観ている"},
            ]
        }
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info(
            "longterm_memory_response", source="mock", memory_count=len(result["memories"]), elapsed_ms=elapsed_ms
        )
        return result

    def parse_for_prompt(self, data: dict) -> str:
        parts = []
        parts.append("\n## 過去の会話記録")
        memory_list = data.get("memories", [])
        if memory_list:
            for mem in memory_list:
                parts.append(f"- [{mem.get('topic', '')}] {mem.get('content', '')}")
        else:
            parts.append("- 会話記録なし")
        return "\n".join(parts)
