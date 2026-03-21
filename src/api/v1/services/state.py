from typing import Any

from pydantic import BaseModel, Field


class SourceState(BaseModel):
    acid: str = ""
    information: Any = Field(default_factory=list)


class FirstMessageState(BaseModel):
    acid: str = ""
    user_attributes: SourceState = Field(default_factory=lambda: SourceState(acid=""))
    longterm_memory: SourceState = Field(default_factory=lambda: SourceState(acid=""))
    prompt: str = ""
    messages: list[dict] = Field(default_factory=list)
    accumulated_messages: list[dict] = Field(default_factory=list)
    retry_count: int = 0
    error: str = ""
    is_success: bool = False
