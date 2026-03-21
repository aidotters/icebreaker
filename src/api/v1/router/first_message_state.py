import time

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.api.v1.dependencies import validate_acid
from src.db.dynamo import get_messages_by_acid, update_message_status

logger = structlog.get_logger()

router = APIRouter()


class UpdateStatusRequest(BaseModel):
    message_id: str


@router.put("/messages")
def update_status(request: UpdateStatusRequest, acid: str = Depends(validate_acid)) -> dict[str, str]:
    structlog.contextvars.bind_contextvars(acid=acid)
    start = time.perf_counter()
    try:
        logger.info("request_received", method="PUT", path="/messages")

        items = get_messages_by_acid(acid, status_filter=[1])
        found = any(item["message_id"] == request.message_id for item in items)
        if not found:
            raise HTTPException(
                status_code=404,
                detail=f"Message {request.message_id} with status=1 not found for acid {acid}",
            )
        update_message_status(acid, request.message_id, new_status=2)

        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms)
        return {"message": "status updated", "acid": acid, "message_id": request.message_id}
    except HTTPException:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info("request_completed", status_code=404, elapsed_ms=elapsed_ms)
        raise
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.error("request_failed", exception=str(e), elapsed_ms=elapsed_ms)
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        structlog.contextvars.clear_contextvars()
