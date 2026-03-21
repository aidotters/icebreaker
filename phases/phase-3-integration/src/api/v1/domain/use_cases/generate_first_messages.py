from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import structlog

from src.api.v1.domain.constants import NON_REALTIME_TTL_SECONDS, REALTIME_TTL_SECONDS
from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.domain.gateways.message_repository import MessageRepository
from src.api.v1.domain.value_objects.message_status import MessageStatus

logger = structlog.get_logger()


class GenerateFirstMessages:
    """POST /messages のビジネスロジック: メッセージ生成→Entity変換→容量内保存"""

    def __init__(self, message_repository: MessageRepository, graph: Any) -> None:
        self.message_repository = message_repository
        self.graph = graph

    def execute(self, acid: str) -> list[FirstMessage]:
        inventory = self.message_repository.count_inventory(acid)

        if not inventory.needs_replenishment:
            logger.info("generate_skipped", reason="inventory full")
            return []

        result: Any = self.graph.invoke({"acid": acid})
        raw_messages: list[dict[str, Any]] = result.get("messages", [])

        if not raw_messages:
            logger.info("generate_no_messages")
            return []

        entities = [self._to_entity(acid, raw) for raw in raw_messages]

        current_inventory = self.message_repository.count_inventory(acid)
        realtime = [e for e in entities if e.realtime]
        non_realtime = [e for e in entities if not e.realtime]

        to_save = realtime[: current_inventory.realtime_capacity] + non_realtime[: current_inventory.non_realtime_capacity]

        if to_save:
            self.message_repository.save_messages(acid, to_save)

        return entities

    def _to_entity(self, acid: str, raw: dict[str, Any]) -> FirstMessage:
        now = datetime.now(timezone.utc)
        is_realtime = raw.get("realtime", False)
        ttl_seconds = REALTIME_TTL_SECONDS if is_realtime else NON_REALTIME_TTL_SECONDS

        return FirstMessage(
            message_id=str(uuid4()),
            acid=acid,
            message=raw["message"],
            source=raw.get("source", "llm"),
            category=raw.get("category", ""),
            realtime=is_realtime,
            expire_at=(now + timedelta(seconds=ttl_seconds)).isoformat(),
            created_at=now.isoformat(),
            status=MessageStatus.UNSELECTED,
        )
