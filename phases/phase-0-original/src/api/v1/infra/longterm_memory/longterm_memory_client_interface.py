from abc import ABC, abstractmethod


class LongtermMemoryClientInterface(ABC):
    @abstractmethod
    def get_memory(self, acid: str) -> dict:
        pass
