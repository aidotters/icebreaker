import time

import structlog

from src.api.v1.infra.longterm_memory.longterm_memory_client_interface import LongtermMemoryClientInterface

logger = structlog.get_logger()


class LongtermMemoryClientImpl(LongtermMemoryClientInterface):
    def get_memory(self, acid: str) -> dict:
        start = time.perf_counter()
        logger.info("longterm_memory_request", acid=acid)
        try:
            raise NotImplementedError("Real longterm memory API client is not implemented yet")
        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.error("longterm_memory_error", exception=str(e), elapsed_ms=elapsed_ms)
            raise
