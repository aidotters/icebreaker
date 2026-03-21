import json

import structlog

from src.api.v1.domain.constants import SYSTEM_PROMPT

logger = structlog.get_logger()

__all__ = ["SYSTEM_PROMPT", "parse_jsonl_response"]


def parse_jsonl_response(response_text: str) -> list[dict]:
    messages = []
    for line in response_text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            if "message" in msg:
                messages.append(msg)
        except json.JSONDecodeError:
            logger.warning("jsonl_parse_failed", line=line)
            continue
    return messages
