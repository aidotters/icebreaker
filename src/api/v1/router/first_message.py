import time

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends

from src.api.v1.dependencies import validate_acid
from src.api.v1.first_messages import make_first_message_json
from src.api.v1.domain.constants import INVENTORY_LIMIT
from src.api.v1.services.constants import RETURN_COUNT
from src.db.dynamo import count_inventory, save_messages, update_message_status

logger = structlog.get_logger()

router = APIRouter()


def _background_generate(acid: str) -> None:
    structlog.contextvars.bind_contextvars(acid=acid)
    try:
        messages = make_first_message_json(acid)
        if messages:
            current_inventory = count_inventory(acid)
            realtime_msgs = [m for m in messages if m.get("realtime") is True]
            non_realtime_msgs = [m for m in messages if m.get("realtime") is not True]

            realtime_capacity = max(0, INVENTORY_LIMIT - current_inventory["realtime"])
            non_realtime_capacity = max(0, INVENTORY_LIMIT - current_inventory["non_realtime"])

            msgs_to_save = realtime_msgs[:realtime_capacity] + non_realtime_msgs[:non_realtime_capacity]
            if msgs_to_save:
                save_messages(acid, msgs_to_save)
    except Exception as e:
        logger.error("background_generation_failed", exception=str(e))
    finally:
        structlog.contextvars.clear_contextvars()


@router.get("/messages")
def get_messages(background_tasks: BackgroundTasks, acid: str = Depends(validate_acid)) -> dict[str, object]:
    structlog.contextvars.bind_contextvars(acid=acid)
    start = time.perf_counter()
    try:
        logger.info("request_received", method="GET", path="/messages")

        inventory = count_inventory(acid)

        if inventory["total"] < RETURN_COUNT:
            messages = make_first_message_json(acid)
            if messages:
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
                return {"messages": messages[:RETURN_COUNT]}

            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms)
            return {"messages": []}

        items = inventory["items"]
        return_messages = items[:RETURN_COUNT]

        for msg in return_messages:
            update_message_status(acid, msg["message_id"], 1)

        needs_background = inventory["realtime"] < INVENTORY_LIMIT or inventory["non_realtime"] < INVENTORY_LIMIT

        if needs_background:
            background_tasks.add_task(_background_generate, acid)

        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms)
        return {"messages": return_messages}
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.error("request_failed", exception=str(e), elapsed_ms=elapsed_ms)
        raise
    finally:
        structlog.contextvars.clear_contextvars()
