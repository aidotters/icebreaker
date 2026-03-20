from typing import TypedDict


class FirstMessageState(TypedDict, total=False):
    acid: str
    user_attributes: dict
    longterm_memory: dict
    prompt: str
    messages: list[dict]
    error: str
    is_success: bool
