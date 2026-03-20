import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.api.v1.dependencies import validate_acid
from src.db.dynamo import get_messages_by_acid, update_message_status

logger = logging.getLogger(__name__)

router = APIRouter()


class UpdateStatusRequest(BaseModel):
    message_id: str


@router.put("/messages")
def update_status(request: UpdateStatusRequest, acid: str = Depends(validate_acid)) -> dict[str, str]:
    try:
        items = get_messages_by_acid(acid, status_filter=[1])
        found = any(item["message_id"] == request.message_id for item in items)
        if not found:
            raise HTTPException(
                status_code=404,
                detail=f"Message {request.message_id} with status=1 not found for acid {acid}",
            )
        update_message_status(acid, request.message_id, new_status=2)
        return {"message": "status updated", "acid": acid, "message_id": request.message_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Status update failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
