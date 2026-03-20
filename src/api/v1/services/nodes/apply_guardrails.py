import logging

from src.api.v1.services.state import FirstMessageState
from src.api.v1.services.guardrail import apply_guardrails as run_guardrails

logger = logging.getLogger(__name__)


def apply_guardrails(state: FirstMessageState) -> dict:
    messages = state.get("messages", [])
    filtered = run_guardrails(messages)
    removed_count = len(messages) - len(filtered)
    if removed_count > 0:
        logger.info(f"Guardrails removed {removed_count} messages")
    return {"messages": filtered}
