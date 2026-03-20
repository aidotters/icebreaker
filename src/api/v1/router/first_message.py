import logging

from fastapi import APIRouter, BackgroundTasks, Depends

from src.api.v1.dependencies import validate_acid
from src.api.v1.first_messages import make_first_message_json
from src.api.v1.services.constants import INVENTORY_LIMIT, RETURN_COUNT
from src.db.dynamo import count_inventory, save_messages, update_message_status

logger = logging.getLogger(__name__)

router = APIRouter()


def _background_generate(acid: str) -> None:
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
        logger.error(f"Background generation failed: {e}")


@router.get("/messages")
def get_messages(background_tasks: BackgroundTasks, acid: str = Depends(validate_acid)) -> dict[str, object]:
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

            return {"messages": messages[:RETURN_COUNT]}

        return {"messages": []}

    items = inventory["items"]
    return_messages = items[:RETURN_COUNT]

    for msg in return_messages:
        update_message_status(acid, msg["message_id"], 1)

    needs_background = inventory["realtime"] < INVENTORY_LIMIT or inventory["non_realtime"] < INVENTORY_LIMIT

    if needs_background:
        background_tasks.add_task(_background_generate, acid)

    return {"messages": return_messages}
