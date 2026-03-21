import structlog

from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()


def parse_for_prompt(state: FirstMessageState) -> dict:
    log = logger.bind(node="parse_for_prompt")
    log.info("node_started")

    user_attrs = state.user_attributes.information
    memories = state.longterm_memory.information

    prompt_parts = []
    prompt_parts.append("## ユーザー属性")
    prompt_parts.append(f"- 年齢: {user_attrs.get('age', '不明')}")
    prompt_parts.append(f"- 性別: {user_attrs.get('gender', '不明')}")
    prompt_parts.append(f"- 居住地: {user_attrs.get('prefecture', '不明')}")
    interests = user_attrs.get("interests", [])
    if interests:
        prompt_parts.append(f"- 趣味: {', '.join(interests)}")

    prompt_parts.append("\n## 過去の会話記録")
    memory_list = memories.get("memories", [])
    if memory_list:
        for mem in memory_list:
            prompt_parts.append(f"- [{mem.get('topic', '')}] {mem.get('content', '')}")
    else:
        prompt_parts.append("- 会話記録なし")

    prompt_parts.append("\n上記の情報を元に、この相手に送るファーストメッセージを5件生成してください。")

    prompt = "\n".join(prompt_parts)
    log.info("node_completed", prompt_length=len(prompt))
    return {"prompt": prompt}
