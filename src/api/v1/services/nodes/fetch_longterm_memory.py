import time

import structlog

from src.api.v1.infra.factory import get_longterm_memory_client
from src.api.v1.services.state import FirstMessageState, SourceState

logger = structlog.get_logger()


def fetch_longterm_memory(state: FirstMessageState) -> dict:
    log = logger.bind(node="fetch_longterm_memory")
    log.info("node_started")
    start = time.perf_counter()
    try:
        client = get_longterm_memory_client()
        memory = client.fetch(state["acid"])
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        memory_count = len(memory.get("memories", []))
        log.info("node_completed", elapsed_ms=elapsed_ms, memory_count=memory_count)
        return {"longterm_memory": SourceState(acid=state["acid"], information=memory)}
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        log.error("node_failed", exception=str(e), elapsed_ms=elapsed_ms)
        return {"longterm_memory": SourceState(acid=state["acid"])}
