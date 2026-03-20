import logging

from src.api.v1.services.state import FirstMessageState
from src.api.v1.services.llm_client import generate_messages, parse_jsonl_response

logger = logging.getLogger(__name__)


def make_first_messages_all(state: FirstMessageState) -> dict:
    prompt = state.get("prompt", "")
    if not prompt:
        return {"messages": [], "error": "No prompt provided"}

    try:
        response_text = generate_messages(prompt)
        messages = parse_jsonl_response(response_text)
        return {"messages": messages}
    except Exception as e:
        logger.error(f"LLM generation failed: {e}")
        return {"messages": []}
