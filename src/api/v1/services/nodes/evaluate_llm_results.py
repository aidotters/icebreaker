import structlog

from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def evaluate_llm_results(state: FirstMessageState) -> dict:
    log = logger.bind(node="evaluate_llm_results")
    log.info("node_started")

    messages = state.get("messages", [])
    error = state.get("error", "")

    if error or not messages:
        log.warning("node_completed", detail="evaluation failed", error=error, message_count=len(messages))
        return {"is_success": False}

    valid_messages = []
    for msg in messages:
        if "message" in msg and isinstance(msg["message"], str) and msg["message"].strip():
            valid_messages.append(msg)

    invalid_count = len(messages) - len(valid_messages)
    if not valid_messages:
        log.warning("node_completed", detail="no valid messages", valid_count=0, invalid_count=invalid_count)
        return {"is_success": False, "messages": []}

    log.info("node_completed", valid_count=len(valid_messages), invalid_count=invalid_count)
    return {"is_success": True, "messages": valid_messages}
