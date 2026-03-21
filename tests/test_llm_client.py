from unittest.mock import MagicMock, patch

from src.api.v1.infra.llm.llm_client_gemini import LlmClientGemini
from src.api.v1.infra.llm.llm_client_interface import LlmClientInterface
from src.api.v1.infra.llm.llm_client_ollama import LlmClientOllama


class TestGetLlmClient:
    """factory.get_llm_client() の切替テスト"""

    def test_get_llm_client_returns_ollama_by_default(self):
        """デフォルトでOllama実装を返す"""
        with patch("src.api.v1.infra.factory.settings") as mock_settings:
            mock_settings.llm_provider = "ollama"
            from src.api.v1.infra.factory import get_llm_client

            client = get_llm_client()
            assert isinstance(client, LlmClientOllama)

    def test_get_llm_client_returns_gemini_when_configured(self):
        """LLM_PROVIDER=gemini でGemini実装を返す"""
        with patch("src.api.v1.infra.factory.settings") as mock_settings:
            mock_settings.llm_provider = "gemini"
            from src.api.v1.infra.factory import get_llm_client

            client = get_llm_client()
            assert isinstance(client, LlmClientGemini)

    def test_get_llm_client_returns_ollama_for_unknown_provider(self):
        """不明なプロバイダ値でOllama実装を返す（フォールバック）"""
        with patch("src.api.v1.infra.factory.settings") as mock_settings:
            mock_settings.llm_provider = "unknown"
            from src.api.v1.infra.factory import get_llm_client

            client = get_llm_client()
            assert isinstance(client, LlmClientOllama)


class TestLlmClientGemini:
    """Gemini実装のユニットテスト"""

    def test_gemini_generate_messages(self):
        """Gemini APIをモックしてメッセージ生成を検証"""
        with patch("src.api.v1.infra.llm.llm_client_gemini.genai") as mock_genai:
            mock_response = MagicMock()
            mock_response.text = '{"message": "こんにちは！", "realtime": false, "category": "挨拶"}'
            mock_client = MagicMock()
            mock_client.models.generate_content.return_value = mock_response
            mock_genai.Client.return_value = mock_client

            client = LlmClientGemini()
            result = client.generate_messages("テストプロンプト")

            assert result == '{"message": "こんにちは！", "realtime": false, "category": "挨拶"}'
            mock_client.models.generate_content.assert_called_once()

    def test_gemini_implements_interface(self):
        """LlmClientInterfaceを実装している"""
        assert issubclass(LlmClientGemini, LlmClientInterface)


class TestLlmClientOllama:
    """Ollama実装のユニットテスト"""

    def test_ollama_generate_messages(self):
        """Ollama APIをモックしてメッセージ生成を検証"""
        with patch("src.api.v1.infra.llm.llm_client_ollama.ollama") as mock_ollama:
            mock_response = MagicMock()
            mock_response.message.content = '{"message": "はじめまして！", "realtime": false, "category": "挨拶"}'
            mock_client = MagicMock()
            mock_client.chat.return_value = mock_response
            mock_ollama.Client.return_value = mock_client

            client = LlmClientOllama()
            result = client.generate_messages("テストプロンプト")

            assert result == '{"message": "はじめまして！", "realtime": false, "category": "挨拶"}'
            mock_client.chat.assert_called_once()

    def test_ollama_implements_interface(self):
        """LlmClientInterfaceを実装している"""
        assert issubclass(LlmClientOllama, LlmClientInterface)


class TestMakeFirstMessagesAllUsesFactory:
    """make_first_messages_all ノードがfactory経由でLLMを呼ぶことを検証"""

    def test_make_first_messages_all_uses_factory(self):
        """ノードがget_llm_client()経由でLLMクライアントを取得する"""
        mock_llm_client = MagicMock()
        mock_llm_client.generate_messages.return_value = '{"message": "テスト", "realtime": false, "category": "挨拶"}'

        with patch(
            "src.api.v1.services.nodes.make_first_messages_all.get_llm_client",
            return_value=mock_llm_client,
        ):
            from src.api.v1.services.nodes.make_first_messages_all import make_first_messages_all

            from src.api.v1.services.state import FirstMessageState

            result = make_first_messages_all(FirstMessageState(prompt="テストプロンプト"))

            mock_llm_client.generate_messages.assert_called_once_with("テストプロンプト")
            assert len(result["messages"]) == 1
            assert result["messages"][0]["message"] == "テスト"
