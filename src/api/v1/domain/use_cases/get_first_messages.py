from __future__ import annotations

from dataclasses import dataclass

import structlog

from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.domain.gateways.message_repository import MessageRepository
from src.api.v1.domain.use_cases.generate_first_messages import GenerateFirstMessages
from src.api.v1.domain.value_objects.message_status import MessageStatus
from src.api.v1.domain.constants import RETURN_COUNT

logger = structlog.get_logger()


@dataclass
class GetMessagesResult:
    messages: list[FirstMessage]
    needs_background_generation: bool


class GetFirstMessages:
    """
    GET /messages のビジネスロジック

    分岐:
    1. ストック < RETURN_COUNT → 同期生成 → 先頭 RETURN_COUNT 件を返却
    2. ストック >= RETURN_COUNT かつ needs_replenishment → ストックから返却 + background flag
    3. ストック >= RETURN_COUNT かつ !needs_replenishment → ストックから返却のみ
    """

    def __init__(
        self,
        message_repository: MessageRepository,
        generate_use_case: GenerateFirstMessages,
    ) -> None:
        self.message_repository = message_repository
        self.generate_use_case = generate_use_case

    def execute(self, acid: str) -> GetMessagesResult:
        inventory = self.message_repository.count_inventory(acid)

        if not inventory.has_sufficient_stock(RETURN_COUNT):
            entities = self.generate_use_case.execute(acid)
            selected = self._select_messages(entities, RETURN_COUNT)
            return GetMessagesResult(
                messages=selected,
                needs_background_generation=False,
            )

        stored = self.message_repository.get_messages(acid, status_filter=[0, 1])
        selected = self._select_messages(stored, RETURN_COUNT)

        self.message_repository.batch_update_status(
            acid,
            [msg.message_id for msg in selected],
            MessageStatus.DISPLAYED,
        )

        return GetMessagesResult(
            messages=selected,
            needs_background_generation=inventory.needs_replenishment,
        )

    def _select_messages(
        self, messages: list[FirstMessage], count: int
    ) -> list[FirstMessage]:
        """リアルタイムメッセージを優先してソートし、先頭 count 件を返す"""
        sorted_msgs = sorted(
            messages, key=lambda m: (not m.realtime, m.created_at)
        )
        return sorted_msgs[:count]
