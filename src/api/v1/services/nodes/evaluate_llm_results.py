import logging

from src.api.v1.services.state import FirstMessageState

logger = logging.getLogger(__name__)


def evaluate_llm_results(state: FirstMessageState) -> dict:
    messages = state.get("messages", [])
    error = state.get("error", "")

    if error or not messages:
        logger.warning(f"LLM results evaluation failed: error={error}, message_count={len(messages)}")
        return {"is_success": False}

    valid_messages = []
    for msg in messages:
        if "message" in msg and isinstance(msg["message"], str) and msg["message"].strip():
            valid_messages.append(msg)

    if not valid_messages:
        logger.warning("No valid messages after evaluation")
        return {"is_success": False, "messages": []}

    return {"is_success": True, "messages": valid_messages}
