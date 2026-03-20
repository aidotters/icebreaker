from __future__ import annotations

import logging
from typing import Any

from src.api.v1.services.graph import compiled_graph

logger = logging.getLogger(__name__)


def make_first_message_json(acid: str) -> list[dict[str, Any]]:
    initial_state = {"acid": acid}
    result: Any = compiled_graph.invoke(initial_state)  # type: ignore[call-overload]
    messages: list[dict[str, Any]] = result.get("messages", [])
    return messages
