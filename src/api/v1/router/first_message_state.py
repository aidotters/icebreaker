import re
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

from src.db.dynamo import get_messages_by_acid, update_message_status

logger = logging.getLogger(__name__)

router = APIRouter()


class UpdateStatusRequest(BaseModel):
    acid: str
    message_id: str

    @field_validator("acid")
    @classmethod
    def validate_acid(cls, v: str) -> str:
        if not re.match(r"^[a-zA-Z0-9]{1,64}$", v):
            raise ValueError("acid must be alphanumeric and between 1 and 64 characters")
        return v


@router.put("/messages")
def update_status(request: UpdateStatusRequest) -> dict[str, str]:
    try:
        items = get_messages_by_acid(request.acid, status_filter=[1])
        found = any(item["message_id"] == request.message_id for item in items)
        if not found:
            raise HTTPException(
                status_code=404,
                detail=f"Message {request.message_id} with status=1 not found for acid {request.acid}",
            )
        update_message_status(request.acid, request.message_id, new_status=2)
        return {"message": "status updated", "acid": request.acid, "message_id": request.message_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Status update failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
