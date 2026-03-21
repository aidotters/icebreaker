import structlog

from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def close_node(state: FirstMessageState) -> dict:
    log = logger.bind(node="close_node")
    log.info("node_started")

    accumulated = state.accumulated_messages
    messages = accumulated + state.messages
    for msg in messages:
        if "source" not in msg:
            msg["source"] = "llm"
    log.info("node_completed", message_count=len(messages))
    return {"messages": messages}
