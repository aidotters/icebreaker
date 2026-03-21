import structlog

from src.api.v1.services.common import generate_message_id
from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def close_node(state: FirstMessageState) -> dict:
    log = logger.bind(node="close_node")
    log.info("node_started")

    accumulated = state.get("accumulated_messages", [])
    messages = accumulated + state.get("messages", [])
    for msg in messages:
        if "message_id" not in msg:
            msg["message_id"] = generate_message_id()
        if "source" not in msg:
            msg["source"] = "llm"
        if "status" not in msg:
            msg["status"] = 0
    log.info("node_completed", message_count=len(messages))
    return {"messages": messages}
