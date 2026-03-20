import logging

from src.api.v1.services.state import FirstMessageState

logger = logging.getLogger(__name__)


def evaluate_fetch_results(state: FirstMessageState) -> dict:
    user_attributes = state.get("user_attributes", {})
    longterm_memory = state.get("longterm_memory", {})

    if not user_attributes:
        logger.warning("user_attributes is empty, using defaults")
        user_attributes = {"age": 0, "gender": "unknown", "prefecture": "不明", "interests": []}

    if not longterm_memory:
        logger.warning("longterm_memory is empty, using defaults")
        longterm_memory = {"memories": []}

    return {
        "user_attributes": user_attributes,
        "longterm_memory": longterm_memory,
    }
