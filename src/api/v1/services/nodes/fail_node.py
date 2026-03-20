import logging

from src.api.v1.services.state import FirstMessageState

logger = logging.getLogger(__name__)


def fail_node(state: FirstMessageState) -> dict:
    error = state.get("error", "Unknown error")
    logger.error(f"Workflow failed: {error}")
    return {"messages": [], "error": error}
