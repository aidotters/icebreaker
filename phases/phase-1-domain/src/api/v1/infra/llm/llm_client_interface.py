from abc import ABC, abstractmethod


class LlmClientInterface(ABC):
    @abstractmethod
    def generate_messages(self, prompt: str) -> str:
        pass
