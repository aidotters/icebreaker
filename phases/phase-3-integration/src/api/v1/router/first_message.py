import time

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends

from src.api.v1.dependencies import validate_acid
from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.infra.factory import get_generate_use_case, get_get_use_case

logger = structlog.get_logger()

router = APIRouter()


def _background_generate(acid: str) -> None:
    structlog.contextvars.bind_contextvars(acid=acid)
    try:
        use_case = get_generate_use_case()
        use_case.execute(acid)
    except Exception as e:
        logger.error("background_generation_failed", exception=str(e))
    finally:
        structlog.contextvars.clear_contextvars()


def _entity_to_dict(entity: FirstMessage) -> dict[str, object]:
    return {
        "message_id": entity.message_id,
        "message": entity.message,
        "source": entity.source,
        "status": int(entity.status),
        "category": entity.category,
        "realtime": entity.realtime,
        "created_at": entity.created_at,
        "expire_at": entity.expire_at,
    }


@router.get("/messages")
def get_messages(background_tasks: BackgroundTasks, acid: str = Depends(validate_acid)) -> dict[str, object]:
    structlog.contextvars.bind_contextvars(acid=acid)
    start = time.perf_counter()
    try:
        logger.info("request_received", method="GET", path="/messages")

        use_case = get_get_use_case()
        result = use_case.execute(acid)

        if result.needs_background_generation:
            background_tasks.add_task(_background_generate, acid)

        messages = [_entity_to_dict(e) for e in result.messages]

        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.info("request_completed", status_code=200, elapsed_ms=elapsed_ms)
        return {"messages": messages}
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.error("request_failed", exception=str(e), elapsed_ms=elapsed_ms)
        raise
    finally:
        structlog.contextvars.clear_contextvars()
