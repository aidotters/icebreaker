from src.api.v1.infra.longterm_memory.longterm_memory_client_interface import LongtermMemoryClientInterface


class LongtermMemoryClientMock(LongtermMemoryClientInterface):
    def get_memory(self, acid: str) -> dict:
        return {
            "memories": [
                {"topic": "旅行", "content": "最近沖縄に旅行に行った"},
                {"topic": "料理", "content": "パスタを作るのが好き"},
                {"topic": "映画", "content": "最近SF映画をよく観ている"},
            ]
        }
