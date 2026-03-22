from dataclasses import dataclass, field
from typing import Any

from typing_extensions import TypedDict


@dataclass
class SourceState:
    acid: str = ""
    information: Any = field(default_factory=list)


class FirstMessageState(TypedDict, total=False):
    acid: str
    user_attributes: SourceState
    longterm_memory: SourceState
    prompt: str
    messages: list[dict]
    accumulated_messages: list[dict]
    retry_count: int
    error: str
    is_success: bool
