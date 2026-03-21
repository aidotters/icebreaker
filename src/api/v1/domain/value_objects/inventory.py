from dataclasses import dataclass

from src.api.v1.domain.constants import INVENTORY_LIMIT


@dataclass(frozen=True)
class Inventory:
    realtime_count: int = 0
    non_realtime_count: int = 0

    @property
    def total(self) -> int:
        return self.realtime_count + self.non_realtime_count

    @property
    def realtime_capacity(self) -> int:
        return max(0, INVENTORY_LIMIT - self.realtime_count)

    @property
    def non_realtime_capacity(self) -> int:
        return max(0, INVENTORY_LIMIT - self.non_realtime_count)

    def has_sufficient_stock(self, required: int) -> bool:
        return self.total >= required

    @property
    def needs_replenishment(self) -> bool:
        """いずれかのカテゴリが上限未満ならバックグラウンド補充が必要"""
        return self.realtime_count < INVENTORY_LIMIT or self.non_realtime_count < INVENTORY_LIMIT
