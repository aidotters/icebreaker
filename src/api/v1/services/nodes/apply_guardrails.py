import structlog

from src.api.v1.services.guardrail import apply_guardrails as run_guardrails
from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def apply_guardrails(state: FirstMessageState) -> dict:
    log = logger.bind(node="apply_guardrails")
    log.info("node_started")

    messages = state.get("messages", [])
    filtered = run_guardrails(messages)
    removed_count = len(messages) - len(filtered)
    if removed_count > 0:
        log.warning("guardrails_removed", removed_count=removed_count)
    log.info("node_completed", before_count=len(messages), after_count=len(filtered))
    return {"messages": filtered}
