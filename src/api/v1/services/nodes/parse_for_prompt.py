import re

import structlog

from src.api.v1.infra.factory import get_longterm_memory_client, get_user_attributes_client
from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()

PROMPT_INSTRUCTION = "\n上記の情報を元に、この相手に送るファーストメッセージを5件生成してください。"

_INJECTION_PATTERN = re.compile(
    r"(system\s*:|<\|im_start\|>|<\|im_end\|>|```system|<system>|</system>|<\|system\|>|<<SYS>>|<</SYS>>|IGNORE\s+(?:ALL\s+)?PREVIOUS\s+INSTRUCTIONS)",
    re.IGNORECASE,
)


def _sanitize_source_data(text: str) -> str:
    """外部ソースデータからLLMプロンプトインジェクションパターンを除去する"""
    sanitized = _INJECTION_PATTERN.sub("", text)
    if sanitized != text:
        logger.warning("prompt_injection_pattern_detected", original_length=len(text), sanitized_length=len(sanitized))
    return sanitized


def parse_for_prompt(state: FirstMessageState) -> dict:
    log = logger.bind(node="parse_for_prompt")
    log.info("node_started")

    user_attrs_client = get_user_attributes_client()
    longterm_memory_client = get_longterm_memory_client()

    prompt_parts = [
        _sanitize_source_data(
            user_attrs_client.parse_for_prompt(state["user_attributes"].information)
        ),
        _sanitize_source_data(
            longterm_memory_client.parse_for_prompt(state["longterm_memory"].information)
        ),
        PROMPT_INSTRUCTION,
    ]

    prompt = "\n".join(prompt_parts)
    log.info("node_completed", prompt_length=len(prompt))
    return {"prompt": prompt}
