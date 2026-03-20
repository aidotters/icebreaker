import logging

from fastapi import APIRouter, Depends

from src.api.v1.dependencies import validate_acid
from src.api.v1.first_messages import make_first_message_json
from src.api.v1.services.constants import INVENTORY_LIMIT
from src.db.dynamo import count_inventory, save_messages

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/messages")
def generate_messages(acid: str = Depends(validate_acid)) -> dict[str, object]:
    inventory = count_inventory(acid)

    if inventory["realtime"] > INVENTORY_LIMIT and inventory["non_realtime"] > INVENTORY_LIMIT:
        return {"messages": [], "skipped": True, "reason": "inventory full"}

    messages = make_first_message_json(acid)

    if not messages:
        return {"messages": [], "skipped": False, "reason": "generation failed"}

    current_inventory = count_inventory(acid)
    realtime_msgs = [m for m in messages if m.get("realtime") is True]
    non_realtime_msgs = [m for m in messages if m.get("realtime") is not True]

    realtime_capacity = max(0, INVENTORY_LIMIT - current_inventory["realtime"])
    non_realtime_capacity = max(0, INVENTORY_LIMIT - current_inventory["non_realtime"])

    msgs_to_save = realtime_msgs[:realtime_capacity] + non_realtime_msgs[:non_realtime_capacity]

    if msgs_to_save:
        save_messages(acid, msgs_to_save)

    return {"messages": messages, "skipped": False, "saved_count": len(msgs_to_save)}
