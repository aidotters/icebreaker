import time

import structlog
from fastapi import APIRouter, Depends

from src.api.v1.dependencies import validate_acid
from src.api.v1.infra.factory import get_generate_use_case

logger = structlog.get_logger()

router = APIRouter()


@router.post("/messages")
def generate_messages(acid: str = Depends(validate_acid)) -> dict[str, object]:
    structlog.contextvars.bind_contextvars(acid=acid)
    start = time.perf_counter()
    try:
        logger.info("request_received", method="POST", path="/messages")

        use_case = get_generate_use_case()
        entities = use_case.execute(acid)

        if not entities:
            elapsed_ms = round((time.perf_counter() - start) * 1000)
            logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms, skipped=True)
            return {"messages": [], "skipped": True, "reason": "inventory full or generation failed"}

        messages = [
            {
                "message": e.message,
                "realtime": e.realtime,
                "category": e.category,
                "source": e.source,
            }
            for e in entities
        ]

        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms)
        return {"messages": messages, "skipped": False, "saved_count": len(entities)}
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.error("request_failed", exception=str(e), elapsed_ms=elapsed_ms)
        raise
    finally:
        structlog.contextvars.clear_contextvars()
