import logging

from src.api.v1.services.state import FirstMessageState
from src.api.v1.services.common import generate_message_id

logger = logging.getLogger(__name__)


def close_node(state: FirstMessageState) -> dict:
    accumulated = state.get("accumulated_messages", [])
    messages = accumulated + state.get("messages", [])
    for msg in messages:
        if "message_id" not in msg:
            msg["message_id"] = generate_message_id()
        if "source" not in msg:
            msg["source"] = "llm"
        if "status" not in msg:
            msg["status"] = 0
    return {"messages": messages}
