import time

import structlog

from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def fail_node(state: FirstMessageState) -> dict:
    start = time.perf_counter()
    log = logger.bind(node="fail_node")
    log.info("node_started")
    error = state.get("error") or "Unknown error"
    log.error("node_failed", reason=error)
    elapsed_ms = round((time.perf_counter() - start) * 1000)
    log.info("node_completed", elapsed_ms=elapsed_ms)
    return {"messages": [], "error": error}
