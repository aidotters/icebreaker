import json

import structlog

logger = structlog.get_logger()

SYSTEM_PROMPT = """あなたはマッチングアプリのファーストメッセージ生成AIです。
ユーザーの属性と過去の会話記録を元に、相手に送る最初のメッセージを5件生成してください。

以下のルールに従ってください:
- 各メッセージは100文字以内
- 親しみやすく丁寧なトーン
- 相手が返信しやすい質問形式を含める
- カテゴリと、リアルタイム性（数時間で陳腐化する話題かどうか）を判定する

出力はJSONL形式で、各行が以下の形式のJSONオブジェクトであること:
{"message": "メッセージ本文", "realtime": true/false, "category": "カテゴリ名"}

5行出力してください。それ以外のテキストは出力しないでください。"""


def parse_jsonl_response(response_text: str) -> list[dict]:
    messages = []
    for line in response_text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            if "message" in msg:
                messages.append(msg)
        except json.JSONDecodeError:
            logger.warning("jsonl_parse_failed", line=line)
            continue
    return messages
