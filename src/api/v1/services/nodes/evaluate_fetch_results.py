import structlog

from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def evaluate_fetch_results(state: FirstMessageState) -> dict:
    log = logger.bind(node="evaluate_fetch_results")
    log.info("node_started")

    user_attributes = state.get("user_attributes", {})
    longterm_memory = state.get("longterm_memory", {})

    used_defaults = False
    if not user_attributes:
        log.warning("user_attributes_empty", detail="using defaults")
        user_attributes = {"age": 0, "gender": "unknown", "prefecture": "不明", "interests": []}
        used_defaults = True

    if not longterm_memory:
        log.warning("longterm_memory_empty", detail="using defaults")
        longterm_memory = {"memories": []}
        used_defaults = True

    log.info("node_completed", used_defaults=used_defaults)
    return {
        "user_attributes": user_attributes,
        "longterm_memory": longterm_memory,
    }
