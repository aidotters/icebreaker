import structlog

from src.api.v1.services.state import FirstMessageState

logger = structlog.get_logger()

PRESET_MESSAGES = [
    {
        "message": "はじめまして！プロフィール拝見しました。よろしくお願いします！",
        "realtime": False,
        "category": "挨拶",
    },
    {"message": "趣味が合いそうだなと思ってメッセージしました！", "realtime": False, "category": "趣味"},
    {"message": "休日はどんなことをして過ごされていますか？", "realtime": False, "category": "趣味"},
    {"message": "最近気になっている場所はありますか？", "realtime": False, "category": "旅行"},
    {"message": "好きな食べ物は何ですか？おすすめがあれば教えてください！", "realtime": False, "category": "料理"},
]


def load_preset_first_messages(state: FirstMessageState) -> dict:
    log = logger.bind(node="load_preset_first_messages")
    log.info("node_started", detail="using preset messages")
    log.info("node_completed", message_count=len(PRESET_MESSAGES))
    return {"messages": PRESET_MESSAGES, "is_success": True}
