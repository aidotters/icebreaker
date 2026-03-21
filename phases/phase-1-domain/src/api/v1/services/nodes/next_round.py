import structlog

from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def next_round(state: FirstMessageState) -> dict:
    log = logger.bind(node="next_round")
    log.info("node_started")

    accumulated = state.accumulated_messages + state.messages
    retry_count = state.retry_count + 1
    log.info("node_completed", accumulated_count=len(accumulated), retry_count=retry_count)
    return {"accumulated_messages": accumulated, "retry_count": retry_count}
