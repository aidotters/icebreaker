import logging

from src.api.v1.infra.factory import get_longterm_memory_client
from src.api.v1.services.state import FirstMessageState

logger = logging.getLogger(__name__)


def fetch_longterm_memory(state: FirstMessageState) -> dict:
    try:
        client = get_longterm_memory_client()
        memory = client.get_memory(state["acid"])
        return {"longterm_memory": memory}
    except Exception as e:
        logger.error(f"Failed to fetch longterm memory: {e}")
        return {"longterm_memory": {}}
