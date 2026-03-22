import time

import structlog

from src.api.v1.infra.factory import get_user_attributes_client
from src.api.v1.services.state import FirstMessageState, SourceState

logger = structlog.get_logger()


def fetch_user_attributes(state: FirstMessageState) -> dict:
    log = logger.bind(node="fetch_user_attributes")
    log.info("node_started")
    start = time.perf_counter()
    try:
        client = get_user_attributes_client()
        attributes = client.fetch(state["acid"])
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        log.info("node_completed", elapsed_ms=elapsed_ms, attribute_count=len(attributes))
        return {"user_attributes": SourceState(acid=state["acid"], information=attributes)}
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        log.error("node_failed", exception=str(e), elapsed_ms=elapsed_ms)
        return {"user_attributes": SourceState(acid=state["acid"])}
