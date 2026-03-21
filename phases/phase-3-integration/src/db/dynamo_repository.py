from __future__ import annotations

from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.domain.gateways.message_repository import MessageRepository
from src.api.v1.domain.value_objects.inventory import Inventory
from src.api.v1.domain.value_objects.message_status import MessageStatus
from src.db.dynamo import (
    count_inventory,
    get_messages_by_acid,
    save_messages,
    update_message_status,
)


class DynamoMessageRepository(MessageRepository):
    """DynamoDB を使った MessageRepository アダプター実装"""

    def save_messages(self, acid: str, messages: list[FirstMessage]) -> None:
        save_messages(acid, messages)

    def get_messages(
        self, acid: str, status_filter: list[int] | None = None
    ) -> list[FirstMessage]:
        items = get_messages_by_acid(acid, status_filter=status_filter)
        return [self._to_entity(item) for item in items]

    def count_inventory(self, acid: str) -> Inventory:
        return count_inventory(acid)

    def update_status(self, acid: str, message_id: str, status: int) -> None:
        update_message_status(acid, message_id, status)

    @staticmethod
    def _to_entity(item: dict) -> FirstMessage:
        return FirstMessage(
            message_id=item["message_id"],
            acid=item["acid"],
            message=item["message"],
            source=item.get("source", "llm"),
            category=item.get("category", ""),
            realtime=item.get("realtime", False),
            expire_at=item.get("expire_at", ""),
            created_at=item.get("created_at", ""),
            status=MessageStatus(item.get("status", 0)),
        )
