from src.api.v1.domain.value_objects.message_status import MessageStatus
from src.api.v1.domain.value_objects.inventory import Inventory


class TestMessageStatus:
    def test_enum_values(self) -> None:
        assert MessageStatus.UNSELECTED == 0
        assert MessageStatus.DISPLAYED == 1
        assert MessageStatus.SELECTED == 2

    def test_int_conversion(self) -> None:
        assert int(MessageStatus.UNSELECTED) == 0
        assert int(MessageStatus.DISPLAYED) == 1
        assert int(MessageStatus.SELECTED) == 2

    def test_from_int(self) -> None:
        assert MessageStatus(0) == MessageStatus.UNSELECTED
        assert MessageStatus(1) == MessageStatus.DISPLAYED
        assert MessageStatus(2) == MessageStatus.SELECTED

    def test_comparison_with_int(self) -> None:
        assert MessageStatus.UNSELECTED == 0
        assert MessageStatus.DISPLAYED == 1
        assert MessageStatus.SELECTED == 2


class TestInventory:
    def test_total(self) -> None:
        inv = Inventory(realtime_count=3, non_realtime_count=2)
        assert inv.total == 5

    def test_realtime_capacity(self) -> None:
        inv = Inventory(realtime_count=4, non_realtime_count=0)
        assert inv.realtime_capacity == 2

    def test_non_realtime_capacity(self) -> None:
        inv = Inventory(realtime_count=0, non_realtime_count=5)
        assert inv.non_realtime_capacity == 1

    def test_capacity_does_not_go_negative(self) -> None:
        inv = Inventory(realtime_count=10, non_realtime_count=10)
        assert inv.realtime_capacity == 0
        assert inv.non_realtime_capacity == 0

    def test_has_sufficient_stock_true(self) -> None:
        inv = Inventory(realtime_count=2, non_realtime_count=1)
        assert inv.has_sufficient_stock(3) is True

    def test_has_sufficient_stock_exact(self) -> None:
        inv = Inventory(realtime_count=2, non_realtime_count=1)
        assert inv.has_sufficient_stock(3) is True

    def test_has_sufficient_stock_false(self) -> None:
        inv = Inventory(realtime_count=1, non_realtime_count=0)
        assert inv.has_sufficient_stock(3) is False

    def test_needs_replenishment_true(self) -> None:
        inv = Inventory(realtime_count=6, non_realtime_count=3)
        assert inv.needs_replenishment is True

    def test_needs_replenishment_false(self) -> None:
        inv = Inventory(realtime_count=6, non_realtime_count=6)
        assert inv.needs_replenishment is False

    def test_needs_replenishment_both_below(self) -> None:
        inv = Inventory(realtime_count=0, non_realtime_count=0)
        assert inv.needs_replenishment is True

    def test_default_values(self) -> None:
        inv = Inventory()
        assert inv.realtime_count == 0
        assert inv.non_realtime_count == 0
        assert inv.total == 0
        assert inv.realtime_capacity == 6
        assert inv.non_realtime_capacity == 6

    def test_frozen(self) -> None:
        inv = Inventory(realtime_count=1, non_realtime_count=2)
        try:
            inv.realtime_count = 5  # type: ignore[misc]
            assert False, "Should raise FrozenInstanceError"
        except AttributeError:
            pass
