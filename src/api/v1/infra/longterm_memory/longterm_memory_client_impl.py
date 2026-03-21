import time

import structlog

from src.api.v1.domain.gateways.source_gateway import SourceGateway

logger = structlog.get_logger()


class LongtermMemoryClientImpl(SourceGateway):
    def fetch(self, acid: str) -> dict:
        start = time.perf_counter()
        logger.info("longterm_memory_request", acid=acid)
        try:
            raise NotImplementedError("Real longterm memory API client is not implemented yet")
        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.error("longterm_memory_error", exception=str(e), elapsed_ms=elapsed_ms)
            raise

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
