import time

import structlog

from src.api.v1.infra.user_attributes.user_attributes_client_interface import UserAttributesClientInterface

logger = structlog.get_logger()


class UserAttributesClientImpl(UserAttributesClientInterface):
    def get_attributes(self, acid: str) -> dict:
        start = time.perf_counter()
        logger.info("user_attributes_request", acid=acid)
        try:
            raise NotImplementedError("Real user attributes API client is not implemented yet")
        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.error("user_attributes_error", exception=str(e), elapsed_ms=elapsed_ms)
            raise
