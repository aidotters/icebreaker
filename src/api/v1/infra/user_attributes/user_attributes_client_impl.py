from src.api.v1.infra.user_attributes.user_attributes_client_interface import UserAttributesClientInterface


class UserAttributesClientImpl(UserAttributesClientInterface):
    def get_attributes(self, acid: str) -> dict:
        raise NotImplementedError("Real user attributes API client is not implemented yet")
