import time

import structlog

from src.api.v1.infra.factory import get_llm_client
from src.api.v1.services.llm_client import parse_jsonl_response
from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def make_first_messages_all(state: FirstMessageState) -> dict:
    log = logger.bind(node="make_first_messages_all")
    log.info("node_started")
    start = time.perf_counter()

    prompt = state.get("prompt", "")
    if not prompt:
        log.warning("node_completed", detail="no prompt provided")
        return {"messages": [], "error": "No prompt provided"}

    try:
        llm_client = get_llm_client()
        response_text = llm_client.generate_messages(prompt)
        messages = parse_jsonl_response(response_text)
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        log.info("node_completed", elapsed_ms=elapsed_ms, message_count=len(messages))
        return {"messages": messages}
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        log.error("node_failed", exception=str(e), elapsed_ms=elapsed_ms)
        return {"messages": []}
