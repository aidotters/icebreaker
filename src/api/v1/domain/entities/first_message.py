from dataclasses import dataclass, field

from src.api.v1.domain.value_objects.message_status import MessageStatus


@dataclass
class FirstMessage:
    message_id: str
    acid: str
    message: str
    source: str  # "llm" | "preset"
    category: str
    realtime: bool
    expire_at: str  # ISO 8601
    created_at: str  # ISO 8601
    status: MessageStatus = field(default=MessageStatus.UNSELECTED)
