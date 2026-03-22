from datetime import datetime, timezone
from unittest.mock import MagicMock

from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.domain.gateways.message_repository import MessageRepository
from src.api.v1.domain.use_cases.generate_first_messages import GenerateFirstMessages
from src.api.v1.domain.use_cases.get_first_messages import GetFirstMessages
from src.api.v1.domain.value_objects.inventory import Inventory
from src.api.v1.domain.value_objects.message_status import MessageStatus


def _make_entity(
    message_id: str = "msg1",
    acid: str = "user1",
    message: str = "hello",
    realtime: bool = False,
    status: MessageStatus = MessageStatus.UNSELECTED,
    created_at: str = "",
) -> FirstMessage:
    if not created_at:
        created_at = datetime.now(timezone.utc).isoformat()
    return FirstMessage(
        message_id=message_id,
        acid=acid,
        message=message,
        source="llm",
        category="趣味",
        realtime=realtime,
        expire_at="2099-01-01T00:00:00+00:00",
        created_at=created_at,
        status=status,
    )


class TestGenerateFirstMessagesToEntity:
    def test_to_entity_creates_valid_entity(self):
        mock_repo = MagicMock(spec=MessageRepository)
        mock_graph = MagicMock()
        use_case = GenerateFirstMessages(message_repository=mock_repo, graph=mock_graph)

        raw = {"message": "hello", "realtime": True, "category": "天気", "source": "llm"}
        entity = use_case._to_entity("user1", raw)

        assert entity.acid == "user1"
        assert entity.message == "hello"
        assert entity.realtime is True
        assert entity.category == "天気"
        assert entity.source == "llm"
        assert entity.status == MessageStatus.UNSELECTED
        assert entity.message_id  # UUID が生成されている
        assert entity.created_at  # タイムスタンプが生成されている
        assert entity.expire_at  # expire_at が生成されている

    def test_to_entity_defaults(self):
        mock_repo = MagicMock(spec=MessageRepository)
        mock_graph = MagicMock()
        use_case = GenerateFirstMessages(message_repository=mock_repo, graph=mock_graph)

        raw = {"message": "hello"}
        entity = use_case._to_entity("user1", raw)

        assert entity.realtime is False
        assert entity.source == "llm"
        assert entity.category == ""


class TestGenerateFirstMessagesCapacity:
    def test_saves_within_capacity(self):
        mock_repo = MagicMock(spec=MessageRepository)
        mock_repo.count_inventory.side_effect = [
            Inventory(realtime_count=0, non_realtime_count=0),  # 初回チェック
            Inventory(realtime_count=0, non_realtime_count=0),  # 保存前チェック
        ]
        mock_graph = MagicMock()
        mock_graph.invoke.return_value = {
            "messages": [
                {"message": "m1", "realtime": True, "category": "天気"},
                {"message": "m2", "realtime": False, "category": "趣味"},
            ]
        }
        use_case = GenerateFirstMessages(message_repository=mock_repo, graph=mock_graph)
        result = use_case.execute("user1")

        assert len(result) == 2
        mock_repo.save_messages.assert_called_once()

    def test_skips_when_inventory_full(self):
        mock_repo = MagicMock(spec=MessageRepository)
        mock_repo.count_inventory.return_value = Inventory(realtime_count=6, non_realtime_count=6)

        mock_graph = MagicMock()
        use_case = GenerateFirstMessages(message_repository=mock_repo, graph=mock_graph)
        result = use_case.execute("user1")

        assert result == []
        mock_graph.invoke.assert_not_called()

    def test_limits_save_to_capacity(self):
        mock_repo = MagicMock(spec=MessageRepository)
        mock_repo.count_inventory.side_effect = [
            Inventory(realtime_count=0, non_realtime_count=0),  # 初回チェック
            Inventory(realtime_count=5, non_realtime_count=5),  # 保存前チェック: 容量1ずつ
        ]
        mock_graph = MagicMock()
        mock_graph.invoke.return_value = {
            "messages": [
                {"message": "rt1", "realtime": True},
                {"message": "rt2", "realtime": True},
                {"message": "nrt1", "realtime": False},
                {"message": "nrt2", "realtime": False},
            ]
        }
        use_case = GenerateFirstMessages(message_repository=mock_repo, graph=mock_graph)
        result = use_case.execute("user1")

        assert len(result) == 4  # 全Entity返却
        saved = mock_repo.save_messages.call_args[0][1]
        assert len(saved) == 2  # 容量内のみ保存


class TestGetFirstMessagesBranching:
    def _make_use_case(self, inventory: Inventory, stored: list[FirstMessage] | None = None):
        mock_repo = MagicMock(spec=MessageRepository)
        mock_repo.count_inventory.return_value = inventory
        if stored is not None:
            mock_repo.get_messages.return_value = stored
        mock_gen = MagicMock(spec=GenerateFirstMessages)
        return GetFirstMessages(message_repository=mock_repo, generate_use_case=mock_gen), mock_repo, mock_gen

    def test_insufficient_stock_triggers_generation(self):
        """ストック < RETURN_COUNT → 同期生成"""
        use_case, mock_repo, mock_gen = self._make_use_case(
            Inventory(realtime_count=1, non_realtime_count=0)
        )
        mock_gen.execute.return_value = [
            _make_entity(message_id=f"gen{i}") for i in range(5)
        ]

        result = use_case.execute("user1")

        mock_gen.execute.assert_called_once_with("user1")
        assert len(result.messages) <= 3
        assert result.needs_background_generation is False

    def test_sufficient_stock_with_replenishment(self):
        """ストック >= RETURN_COUNT かつ needs_replenishment → background flag"""
        stored = [_make_entity(message_id=f"msg{i}") for i in range(4)]
        use_case, mock_repo, mock_gen = self._make_use_case(
            Inventory(realtime_count=2, non_realtime_count=2),
            stored=stored,
        )

        result = use_case.execute("user1")

        mock_gen.execute.assert_not_called()
        assert len(result.messages) == 3
        assert result.needs_background_generation is True
        mock_repo.batch_update_status.assert_called_once()
        call_args = mock_repo.batch_update_status.call_args
        assert len(call_args[0][1]) == 3  # 3 message_ids

    def test_sufficient_stock_no_replenishment(self):
        """ストック >= RETURN_COUNT かつ !needs_replenishment → 返却のみ"""
        stored = [_make_entity(message_id=f"msg{i}") for i in range(6)]
        use_case, mock_repo, mock_gen = self._make_use_case(
            Inventory(realtime_count=6, non_realtime_count=6),
            stored=stored,
        )

        result = use_case.execute("user1")

        mock_gen.execute.assert_not_called()
        assert len(result.messages) == 3
        assert result.needs_background_generation is False
        mock_repo.batch_update_status.assert_called_once()


class TestGetFirstMessagesSelectMessages:
    def test_realtime_messages_prioritized(self):
        """リアルタイムメッセージが優先される"""
        mock_repo = MagicMock(spec=MessageRepository)
        mock_gen = MagicMock(spec=GenerateFirstMessages)
        use_case = GetFirstMessages(message_repository=mock_repo, generate_use_case=mock_gen)

        messages = [
            _make_entity(message_id="nrt1", realtime=False, created_at="2026-01-01T00:00:00+00:00"),
            _make_entity(message_id="rt1", realtime=True, created_at="2026-01-01T00:01:00+00:00"),
            _make_entity(message_id="nrt2", realtime=False, created_at="2026-01-01T00:02:00+00:00"),
            _make_entity(message_id="rt2", realtime=True, created_at="2026-01-01T00:03:00+00:00"),
        ]

        selected = use_case._select_messages(messages, 3)

        assert len(selected) == 3
        assert selected[0].message_id == "rt1"
        assert selected[1].message_id == "rt2"
        assert selected[2].message_id == "nrt1"

    def test_select_messages_fewer_than_count(self):
        """メッセージ数が count 未満の場合は全件返す"""
        mock_repo = MagicMock(spec=MessageRepository)
        mock_gen = MagicMock(spec=GenerateFirstMessages)
        use_case = GetFirstMessages(message_repository=mock_repo, generate_use_case=mock_gen)

        messages = [_make_entity(message_id="msg1")]
        selected = use_case._select_messages(messages, 3)
        assert len(selected) == 1
