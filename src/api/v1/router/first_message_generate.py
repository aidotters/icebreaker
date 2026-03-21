import time

import structlog
from fastapi import APIRouter, Depends

from src.api.v1.dependencies import validate_acid
from src.api.v1.first_messages import make_first_message_json
from src.api.v1.services.constants import INVENTORY_LIMIT
from src.db.dynamo import count_inventory, save_messages

logger = structlog.get_logger()

router = APIRouter()


@router.post("/messages")
def generate_messages(acid: str = Depends(validate_acid)) -> dict[str, object]:
    structlog.contextvars.bind_contextvars(acid=acid)
    start = time.perf_counter()
    try:
        logger.info("request_received", method="POST", path="/messages")

        inventory = count_inventory(acid)

        if inventory["realtime"] > INVENTORY_LIMIT and inventory["non_realtime"] > INVENTORY_LIMIT:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms, skipped=True)
            return {"messages": [], "skipped": True, "reason": "inventory full"}

        messages = make_first_message_json(acid)

        if not messages:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms, skipped=False)
            return {"messages": [], "skipped": False, "reason": "generation failed"}

        current_inventory = count_inventory(acid)
        realtime_msgs = [m for m in messages if m.get("realtime") is True]
        non_realtime_msgs = [m for m in messages if m.get("realtime") is not True]

        realtime_capacity = max(0, INVENTORY_LIMIT - current_inventory["realtime"])
        non_realtime_capacity = max(0, INVENTORY_LIMIT - current_inventory["non_realtime"])

        msgs_to_save = realtime_msgs[:realtime_capacity] + non_realtime_msgs[:non_realtime_capacity]

        if msgs_to_save:
            save_messages(acid, msgs_to_save)

        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms)
        return {"messages": messages, "skipped": False, "saved_count": len(msgs_to_save)}
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.error("request_failed", exception=str(e), elapsed_ms=elapsed_ms)
        raise
    finally:
        structlog.contextvars.clear_contextvars()
