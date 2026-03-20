import json
import logging

from google import genai

from src.api.v1.config import settings

logger = logging.getLogger(__name__)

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


def generate_messages(prompt: str) -> str:
    client = genai.Client(api_key=settings.google_api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=genai.types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.8,
        ),
    )
    return response.text or ""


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
            logger.warning(f"Failed to parse JSONL line: {line}")
            continue
    return messages
