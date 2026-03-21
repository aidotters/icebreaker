from unittest.mock import MagicMock, patch

import pytest

from src.api.v1.services.constants import MAX_RETRY_COUNT, RETURN_COUNT
from src.api.v1.services.nodes.close_node import close_node
from src.api.v1.services.nodes.decide_next_node import decide_after_guardrails
from src.api.v1.services.nodes.next_round import next_round
from src.api.v1.services.state import FirstMessageState


class TestDecideAfterGuardrails:
    """decide_after_guardrails 関数のユニットテスト"""

    def test_enough_messages_returns_close_node(self):
        """accumulated(2) + messages(1) = 3 >= RETURN_COUNT → close_node"""
        state = FirstMessageState(
            accumulated_messages=[{"message": "m1"}, {"message": "m2"}],
            messages=[{"message": "m3"}],
            retry_count=0,
        )
        assert decide_after_guardrails(state) == "close_node"

    def test_no_messages_and_no_retry_returns_next_round(self):
        """accumulated(0) + messages(0) = 0 < RETURN_COUNT, retry 0 → next_round"""
        state = FirstMessageState(
            accumulated_messages=[],
            messages=[],
            retry_count=0,
        )
        assert decide_after_guardrails(state) == "next_round"

    def test_insufficient_but_max_retry_returns_close_node(self):
        """accumulated(1) + messages(1) = 2 < RETURN_COUNT, retry=MAX → close_node"""
        state = FirstMessageState(
            accumulated_messages=[{"message": "m1"}],
            messages=[{"message": "m2"}],
            retry_count=MAX_RETRY_COUNT,
        )
        assert decide_after_guardrails(state) == "close_node"

    def test_insufficient_and_below_max_retry_returns_next_round(self):
        """accumulated(1) + messages(0) = 1 < RETURN_COUNT, retry=1 < MAX → next_round"""
        state = FirstMessageState(
            accumulated_messages=[{"message": "m1"}],
            messages=[],
            retry_count=1,
        )
        assert decide_after_guardrails(state) == "next_round"

    def test_defaults_when_fields_missing(self):
        """state にフィールドがない場合のデフォルト動作"""
        state = FirstMessageState()
        assert decide_after_guardrails(state) == "next_round"

    def test_exactly_return_count_returns_close_node(self):
        """ちょうど RETURN_COUNT 件で close_node"""
        state = FirstMessageState(
            accumulated_messages=[{"message": f"m{i}"} for i in range(RETURN_COUNT)],
            messages=[],
            retry_count=0,
        )
        assert decide_after_guardrails(state) == "close_node"


class TestNextRound:
    """next_round ノードのユニットテスト"""

    def test_accumulates_messages(self):
        """messages が accumulated_messages に累積される"""
        state = FirstMessageState(
            accumulated_messages=[{"message": "m1"}],
            messages=[{"message": "m2"}, {"message": "m3"}],
            retry_count=0,
        )
        result = next_round(state)
        assert len(result["accumulated_messages"]) == 3
        assert result["accumulated_messages"][0]["message"] == "m1"
        assert result["accumulated_messages"][1]["message"] == "m2"
        assert result["accumulated_messages"][2]["message"] == "m3"

    def test_increments_retry_count(self):
        """retry_count がインクリメントされる"""
        state = FirstMessageState(
            accumulated_messages=[],
            messages=[{"message": "m1"}],
            retry_count=0,
        )
        result = next_round(state)
        assert result["retry_count"] == 1

    def test_handles_empty_state(self):
        """state にフィールドがない場合のデフォルト動作"""
        state = FirstMessageState()
        result = next_round(state)
        assert result["accumulated_messages"] == []
        assert result["retry_count"] == 1

    def test_second_retry(self):
        """2回目のリトライで正しく累積される"""
        state = FirstMessageState(
            accumulated_messages=[{"message": "m1"}, {"message": "m2"}],
            messages=[{"message": "m3"}],
            retry_count=1,
        )
        result = next_round(state)
        assert len(result["accumulated_messages"]) == 3
        assert result["retry_count"] == 2


class TestCloseNodeWithAccumulated:
    """close_node の accumulated_messages 統合テスト"""

    def test_merges_accumulated_and_messages(self):
        """accumulated_messages + messages が統合される"""
        state = FirstMessageState(
            accumulated_messages=[{"message": "m1"}],
            messages=[{"message": "m2"}, {"message": "m3"}],
        )
        result = close_node(state)
        assert len(result["messages"]) == 3
        for msg in result["messages"]:
            assert "source" in msg
            assert "message_id" not in msg
            assert "status" not in msg

    def test_empty_accumulated_preserves_existing_behavior(self):
        """accumulated_messages が空の場合は既存動作と同一"""
        state = FirstMessageState(
            accumulated_messages=[],
            messages=[{"message": "m1"}, {"message": "m2"}],
        )
        result = close_node(state)
        assert len(result["messages"]) == 2

    def test_no_accumulated_field_preserves_existing_behavior(self):
        """accumulated_messages フィールドなしの場合は既存動作と同一"""
        state = FirstMessageState(
            messages=[{"message": "m1"}],
        )
        result = close_node(state)
        assert len(result["messages"]) == 1
        assert result["messages"][0]["source"] == "llm"


class TestGraphIntegration:
    """グラフ全体でリトライフローが正しく動作するテスト"""

    @pytest.fixture
    def _mock_infra(self):
        """外部サービス呼び出しをモック化"""
        with (
            patch("src.api.v1.services.nodes.fetch_user_attributes.get_user_attributes_client") as mock_ua,
            patch("src.api.v1.services.nodes.fetch_longterm_memory.get_longterm_memory_client") as mock_lm,
        ):
            mock_ua.return_value.get_attributes.return_value = {}
            mock_lm.return_value.get_memory.return_value = {}
            yield

    def _make_jsonl(self, messages: list[dict]) -> str:
        import json

        return "\n".join(json.dumps(m, ensure_ascii=False) for m in messages)

    def test_no_retry_when_enough_messages(self, _mock_infra):
        """1回目で3件以上: リトライなし"""
        msgs = [{"message": f"msg{i}", "realtime": False, "category": "趣味"} for i in range(5)]
        mock_response = self._make_jsonl(msgs)

        mock_llm = MagicMock()
        mock_llm.generate_messages.return_value = mock_response
        with patch(
            "src.api.v1.services.nodes.make_first_messages_all.get_llm_client",
            return_value=mock_llm,
        ):
            from src.api.v1.services.graph import build_graph

            graph = build_graph().compile()
            result = graph.invoke({"acid": "testuser"})

            assert mock_llm.generate_messages.call_count == 1
            assert len(result["messages"]) >= RETURN_COUNT

    def test_retry_then_enough_messages(self, _mock_infra):
        """1回目2件→リトライで3件以上: リトライ後に停止"""
        first_round = [{"message": f"msg{i}", "realtime": False, "category": "趣味"} for i in range(2)]
        second_round = [{"message": f"retry_msg{i}", "realtime": False, "category": "趣味"} for i in range(3)]

        call_count = 0

        def mock_generate(prompt):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return self._make_jsonl(first_round)
            return self._make_jsonl(second_round)

        mock_llm = MagicMock()
        mock_llm.generate_messages.side_effect = mock_generate
        with (
            patch(
                "src.api.v1.services.nodes.make_first_messages_all.get_llm_client",
                return_value=mock_llm,
            ),
            patch(
                "src.api.v1.services.guardrail.check_message",
                return_value=True,
            ),
        ):
            from src.api.v1.services.graph import build_graph

            graph = build_graph().compile()
            result = graph.invoke({"acid": "testuser"})

            assert call_count == 2
            assert len(result["messages"]) >= RETURN_COUNT

    def test_max_retry_stops_with_partial_messages(self, _mock_infra):
        """最大リトライ回数到達: 上限で停止し取得分を返却"""
        one_msg = [{"message": "single", "realtime": False, "category": "趣味"}]

        mock_llm = MagicMock()
        mock_llm.generate_messages.return_value = self._make_jsonl(one_msg)
        with (
            patch(
                "src.api.v1.services.nodes.make_first_messages_all.get_llm_client",
                return_value=mock_llm,
            ),
            patch(
                "src.api.v1.services.guardrail.check_message",
                return_value=False,
            ),
        ):
            from src.api.v1.services.graph import build_graph

            graph = build_graph().compile()
            result = graph.invoke({"acid": "testuser"})

            # 初回 + MAX_RETRY_COUNT 回のリトライ（ガードレールで全除外されるため累積0）
            assert mock_llm.generate_messages.call_count == 1 + MAX_RETRY_COUNT
            assert len(result["messages"]) == 0

    def test_llm_error_during_retry_preserves_accumulated(self, _mock_infra):
        """リトライ中のLLMエラー時に累積メッセージが保持される"""
        first_round = [{"message": f"msg{i}", "realtime": False, "category": "趣味"} for i in range(2)]
        third_round = [{"message": f"retry2_msg{i}", "realtime": False, "category": "趣味"} for i in range(3)]

        call_count = 0

        def mock_generate(prompt):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return self._make_jsonl(first_round)
            if call_count == 2:
                raise RuntimeError("LLM API error")
            return self._make_jsonl(third_round)

        mock_llm = MagicMock()
        mock_llm.generate_messages.side_effect = mock_generate
        with (
            patch(
                "src.api.v1.services.nodes.make_first_messages_all.get_llm_client",
                return_value=mock_llm,
            ),
            patch(
                "src.api.v1.services.guardrail.check_message",
                return_value=True,
            ),
        ):
            from src.api.v1.services.graph import build_graph

            graph = build_graph().compile()
            result = graph.invoke({"acid": "testuser"})

            # 1回目: 2件取得 → リトライ
            # 2回目: LLMエラー → messages=[] → リトライ継続（accumulated 2件保持）
            # 3回目: 3件取得 → accumulated(2) + messages(3) = 5 >= RETURN_COUNT → 終了
            assert call_count == 3
            assert len(result["messages"]) >= RETURN_COUNT
            # 1回目の2件が保持されていることを確認
            first_round_msgs = [m for m in result["messages"] if m["message"].startswith("msg")]
            assert len(first_round_msgs) == 2
