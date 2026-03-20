from src.api.v1.services.constants import MAX_MESSAGE_LENGTH, NG_WORDS


def check_message(message: str) -> bool:
    if len(message) > MAX_MESSAGE_LENGTH:
        return False
    for ng_word in NG_WORDS:
        if ng_word in message:
            return False
    return True


def apply_guardrails(messages: list[dict]) -> list[dict]:
    return [msg for msg in messages if check_message(msg.get("message", ""))]
