from abc import ABC, abstractmethod


class LlmGateway(ABC):
    @abstractmethod
    def generate_messages(self, prompt: str) -> str:
        """プロンプトを渡してLLMにメッセージ生成を依頼し、生テキストを返す"""
        ...
