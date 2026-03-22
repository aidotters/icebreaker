import time

import structlog

from src.api.v1.services.constants import MAX_RETRY_COUNT, RETURN_COUNT
from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def decide_after_llm_eval(state: FirstMessageState) -> str:
    start = time.perf_counter()
    log = logger.bind(node="decide_after_llm_eval")
    log.info("node_started")
    if state.get("is_success", False):
        log.info("decision", next_node="apply_guardrails")
        result = "apply_guardrails"
    elif state.get("error", ""):
        log.info("decision", next_node="fail_node")
        result = "fail_node"
    elif state.get("accumulated_messages", []):
        log.info("decision", next_node="apply_guardrails", detail="retry with accumulated messages")
        result = "apply_guardrails"
    else:
        log.info("decision", next_node="load_preset")
        result = "load_preset"
    elapsed_ms = round((time.perf_counter() - start) * 1000)
    log.info("node_completed", elapsed_ms=elapsed_ms, next_node=result)
    return result


def decide_after_guardrails(state: FirstMessageState) -> str:
    start = time.perf_counter()
    log = logger.bind(node="decide_after_guardrails")
    log.info("node_started")
    accumulated = state.get("accumulated_messages", [])
    messages = state.get("messages", [])
    retry_count = state.get("retry_count", 0)

    total = len(accumulated) + len(messages)
    if total >= RETURN_COUNT:
        log.info("decision", next_node="close_node", total_messages=total)
        result = "close_node"
    elif retry_count >= MAX_RETRY_COUNT:
        log.info("decision", next_node="close_node", detail="max retries reached", retry_count=retry_count)
        result = "close_node"
    else:
        log.info("decision", next_node="next_round", total_messages=total, retry_count=retry_count)
        result = "next_round"
    elapsed_ms = round((time.perf_counter() - start) * 1000)
    log.info("node_completed", elapsed_ms=elapsed_ms, next_node=result)
    return result
