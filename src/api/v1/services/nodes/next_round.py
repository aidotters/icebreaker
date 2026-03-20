import logging

from src.api.v1.services.state import FirstMessageState

logger = logging.getLogger(__name__)


def next_round(state: FirstMessageState) -> dict:
    accumulated = state.get("accumulated_messages", []) + state.get("messages", [])
    retry_count = state.get("retry_count", 0) + 1
    logger.info(f"next_round: accumulated={len(accumulated)} messages, retry_count={retry_count}")
    return {"accumulated_messages": accumulated, "retry_count": retry_count}
