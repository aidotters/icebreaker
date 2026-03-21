from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.domain.value_objects.message_status import MessageStatus


class TestFirstMessage:
    def test_create_with_all_fields(self) -> None:
        msg = FirstMessage(
            message_id="test-id-001",
            acid="user-abc",
            message="こんにちは！趣味は何ですか？",
            source="llm",
            category="趣味",
            realtime=False,
            expire_at="2026-03-28T00:00:00+00:00",
            created_at="2026-03-21T00:00:00+00:00",
            status=MessageStatus.DISPLAYED,
        )
        assert msg.message_id == "test-id-001"
        assert msg.acid == "user-abc"
        assert msg.message == "こんにちは！趣味は何ですか？"
        assert msg.source == "llm"
        assert msg.category == "趣味"
        assert msg.realtime is False
        assert msg.expire_at == "2026-03-28T00:00:00+00:00"
        assert msg.created_at == "2026-03-21T00:00:00+00:00"
        assert msg.status == MessageStatus.DISPLAYED

    def test_default_status_is_unselected(self) -> None:
        msg = FirstMessage(
            message_id="test-id-002",
            acid="user-abc",
            message="今日の天気はいいですね！",
            source="llm",
            category="天気",
            realtime=True,
            expire_at="2026-03-21T02:00:00+00:00",
            created_at="2026-03-21T00:00:00+00:00",
        )
        assert msg.status == MessageStatus.UNSELECTED
        assert msg.status == 0

    def test_status_as_int(self) -> None:
        msg = FirstMessage(
            message_id="test-id-003",
            acid="user-abc",
            message="映画はお好きですか？",
            source="preset",
            category="映画",
            realtime=False,
            expire_at="2026-03-28T00:00:00+00:00",
            created_at="2026-03-21T00:00:00+00:00",
            status=MessageStatus.SELECTED,
        )
        assert int(msg.status) == 2
