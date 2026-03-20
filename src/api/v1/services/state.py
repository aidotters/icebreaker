from typing import TypedDict


class FirstMessageState(TypedDict, total=False):
    acid: str
    user_attributes: dict
    longterm_memory: dict
    prompt: str
    messages: list[dict]
    accumulated_messages: list[dict]
    retry_count: int
    error: str
    is_success: bool
