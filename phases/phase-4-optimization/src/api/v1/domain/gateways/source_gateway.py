from abc import ABC, abstractmethod


class SourceGateway(ABC):
    @abstractmethod
    def fetch(self, acid: str) -> dict:
        """ソースデータを取得し、dict に正規化して返す"""
        ...

    @abstractmethod
    def parse_for_prompt(self, data: dict) -> str:
        """取得データをLLMプロンプト用文字列に変換"""
        ...
