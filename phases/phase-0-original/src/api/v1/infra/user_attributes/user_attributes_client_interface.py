from abc import ABC, abstractmethod


class UserAttributesClientInterface(ABC):
    @abstractmethod
    def get_attributes(self, acid: str) -> dict:
        pass
