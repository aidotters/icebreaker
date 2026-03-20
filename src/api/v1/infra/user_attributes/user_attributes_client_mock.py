from src.api.v1.infra.user_attributes.user_attributes_client_interface import UserAttributesClientInterface


class UserAttributesClientMock(UserAttributesClientInterface):
    def get_attributes(self, acid: str) -> dict:
        return {
            "age": 30,
            "gender": "male",
            "prefecture": "東京都",
            "interests": ["スポーツ", "音楽", "映画"],
        }
