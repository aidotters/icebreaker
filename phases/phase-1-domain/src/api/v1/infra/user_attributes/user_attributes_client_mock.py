import time

import structlog

from src.api.v1.infra.user_attributes.user_attributes_client_interface import UserAttributesClientInterface

logger = structlog.get_logger()


class UserAttributesClientMock(UserAttributesClientInterface):
    def get_attributes(self, acid: str) -> dict:
        start = time.perf_counter()
        result = {
            "age": 30,
            "gender": "male",
            "prefecture": "東京都",
            "interests": ["スポーツ", "音楽", "映画"],
        }
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info("user_attributes_response", source="mock", attribute_count=len(result), elapsed_ms=elapsed_ms)
        return result
