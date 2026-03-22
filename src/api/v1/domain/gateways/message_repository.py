from __future__ import annotations

from abc import ABC, abstractmethod

from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.domain.value_objects.inventory import Inventory


class MessageRepository(ABC):
    @abstractmethod
    def save_messages(self, acid: str, messages: list[FirstMessage]) -> None: ...

    @abstractmethod
    def get_messages(self, acid: str, status_filter: list[int] | None = None) -> list[FirstMessage]: ...

    @abstractmethod
    def count_inventory(self, acid: str) -> Inventory: ...

    @abstractmethod
    def update_status(self, acid: str, message_id: str, status: int) -> None: ...

    def batch_update_status(self, acid: str, message_ids: list[str], status: int) -> None:
        """複数メッセージのステータスを一括更新する。デフォルトはループ呼び出し。"""
        for message_id in message_ids:
            self.update_status(acid, message_id, status)
