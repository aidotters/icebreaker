from src.api.v1.infra.longterm_memory.longterm_memory_client_interface import LongtermMemoryClientInterface


class LongtermMemoryClientImpl(LongtermMemoryClientInterface):
    def get_memory(self, acid: str) -> dict:
        raise NotImplementedError("Real longterm memory API client is not implemented yet")
