import time

import structlog

from src.api.v1.infra.longterm_memory.longterm_memory_client_interface import LongtermMemoryClientInterface

logger = structlog.get_logger()


class LongtermMemoryClientMock(LongtermMemoryClientInterface):
    def get_memory(self, acid: str) -> dict:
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
