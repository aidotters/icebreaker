import logging

from src.api.v1.infra.factory import get_user_attributes_client
from src.api.v1.services.state import FirstMessageState

logger = logging.getLogger(__name__)


def fetch_user_attributes(state: FirstMessageState) -> dict:
    try:
        client = get_user_attributes_client()
        attributes = client.get_attributes(state["acid"])
        return {"user_attributes": attributes}
    except Exception as e:
        logger.error(f"Failed to fetch user attributes: {e}")
        return {"user_attributes": {}}
