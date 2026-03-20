from src.api.v1.services.state import FirstMessageState


def decide_after_llm_eval(state: FirstMessageState) -> str:
    if state.get("is_success"):
        return "apply_guardrails"
    # error フィールドは make_first_messages_all が "No prompt provided" 時にセット
    if state.get("error"):
        return "fail_node"
    return "load_preset"
