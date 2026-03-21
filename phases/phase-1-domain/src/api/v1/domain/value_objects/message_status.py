from enum import IntEnum


class MessageStatus(IntEnum):
    UNSELECTED = 0  # 未選択（生成直後）
    DISPLAYED = 1  # 表示中（クライアントに配信済み）
    SELECTED = 2  # 選択済み（ユーザーが選択）
