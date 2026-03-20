from src.api.v1.services.constants import MAX_RETRY_COUNT, RETURN_COUNT
from src.api.v1.services.state import FirstMessageState


def decide_after_llm_eval(state: FirstMessageState) -> str:
    if state.get("is_success"):
        return "apply_guardrails"
    # error フィールドは make_first_messages_all が "No prompt provided" 時にセット
    if state.get("error"):
        return "fail_node"
    # リトライ中（累積メッセージあり）のLLM失敗時はリトライループを継続
    if state.get("accumulated_messages"):
        return "apply_guardrails"
    return "load_preset"


def decide_after_guardrails(state: FirstMessageState) -> str:
    accumulated = state.get("accumulated_messages", [])
    messages = state.get("messages", [])
    retry_count = state.get("retry_count", 0)

    if len(accumulated) + len(messages) >= RETURN_COUNT:
        return "close_node"
    if retry_count >= MAX_RETRY_COUNT:
        return "close_node"
    return "next_round"
