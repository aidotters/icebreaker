from __future__ import annotations

from src.api.v1.schemas import FirstMessagesState, SourceState
from src.api.v1.services.prompts.parse_info import (
    parse_dice,
    parse_longterm_memory,
    parse_user_profile,
)
from src.utils.logger import get_logger
from src.utils.logging.message_catalog import get_message_short
from src.utils.logging.message_ids import MessageIDs

logger = get_logger(__name__)


async def parse_for_prompt(
    cfg, state: FirstMessagesState, source: str = "all"
) -> FirstMessagesState:
    """
    フェッチ済みの生データを LLM に渡しやすい形へ整形するノード。

    役割（最小実装）:
    - profile/dice は parse_info のユーティリティを使い human-friendly summary を作成
    - history は parse_longterm_memory を呼び出して llm 向けに整形した履歴を作成
    - combined dict を state.all.information に格納 (make_first_message_all がそれを使えるように)
    - history 用の整形結果は state.history.information_prompt に格納して互換性を担保
    """
    logger.info(
        log_id=MessageIDs.WORKFLOW_PARSE_FOR_PROMPT_START,
        message=get_message_short(MessageIDs.WORKFLOW_PARSE_FOR_PROMPT_START),
        message_detail="parse_for_prompt: 取得情報のプロンプト用解析を開始します",
    )

    try:
        # state が dict かオブジェクトかに対応するユーティリティ
        def _sget(key: str, default=None):
            if isinstance(state, dict):
                return state.get(key, default)
            return getattr(state, key, default)

        def _get_src_info(name: str, default):
            try:
                if isinstance(state, dict):
                    src = state.get(name, None)
                    if src is None:
                        return default
                    if isinstance(src, dict):
                        return src.get("information", default)
                    # 非 dict のケースは属性アクセスを試みる（互換性）
                    return getattr(src, "information", default)
                else:
                    src_state = getattr(state, name, None)
                    if src_state is None:
                        return default
                    return getattr(src_state, "information", default)
            except Exception:
                return default

        profile_info = _get_src_info("profile", {})
        attributes_info = _get_src_info("attributes", {})
        dice_info = _get_src_info("dice", {})

        # history は information_prompt を優先して使い、なければ information を使う
        try:
            if isinstance(state, dict):
                hsrc = state.get("history", None) or {}
                if isinstance(hsrc, dict):
                    history_info = (
                        hsrc.get("information_prompt") or hsrc.get("information") or []
                    )
                else:
                    history_info = (
                        getattr(hsrc, "information_prompt", None)
                        or getattr(hsrc, "information", [])
                        if hsrc is not None
                        else []
                    )
            else:
                hsrc = getattr(state, "history", None)
                history_info = (
                    getattr(hsrc, "information_prompt", None)
                    or getattr(hsrc, "information", [])
                    if hsrc is not None
                    else []
                )
            if history_info is None:
                history_info = []
        except Exception:
            history_info = _get_src_info("history", [])

        # agent_id があれば parse_longterm_memory に渡す（発話キー決定のため）
        try:
            if isinstance(state, dict):
                agent = _sget("agent", {}) or {}
                agent_id = agent.get("agent_id") or agent.get("id")
            else:
                agent = getattr(state, "agent", None)
                agent_id = getattr(agent, "agent_id", None) or getattr(
                    agent, "id", None
                )
        except Exception:
            agent_id = None

        # parse utilities を使って要約/正規化を作成
        # 生データの先頭500文字をプレビューとしてログ出力するユーティリティを用意し、
        # parse 結果が空の場合はプレビューをフォールバックとして利用する。
        def _preview(v) -> str:
            try:
                if v is None:
                    return ""
                s = str(v)
                return s[:500]
            except Exception:
                return ""

        try:
            parsed_profile = parse_user_profile(
                profile_info or {}, top_n=getattr(cfg, "TOP_N_USER_PROFILE", 3)
            )
            profile_summary = (
                parsed_profile.get("summary", "")
                if isinstance(parsed_profile, dict)
                else ""
            )
            # フォールバック: parse が空ならプレビューを使う
            if not profile_summary:
                profile_summary = _preview(profile_info)
        except Exception:
            profile_summary = _preview(profile_info)

        try:
            parsed_dice = parse_dice(
                dice_info or {}, top_n=getattr(cfg, "TOP_N_DICE", 3)
            )
            dice_summary = (
                parsed_dice.get("summary", "") if isinstance(parsed_dice, dict) else ""
            )
            if not dice_summary:
                dice_summary = _preview(dice_info)
        except Exception:
            dice_summary = _preview(dice_info)

        try:
            parsed_history = parse_longterm_memory(
                history_info or [], agent_id=agent_id
            )
            # parsed_history が空の場合は history のプレビュー文字列も combined.history_raw として残るので、
            # make_first_message_all 側で利用可能
        except Exception:
            parsed_history = []

        combined = {
            "profile": profile_summary,
            "profile_summary": profile_summary,
            "attributes": attributes_info or {},
            "dice": dice_summary,
            "dice_summary": dice_summary,
            "history": parsed_history,
            "history_raw": history_info or [],
        }

        # state.all に combined を保存（互換性のため SourceState 相当を作成）
        # 目的: make_first_message_all が合成情報(combined)を参照できるようにし、
        # downstream が per-source を参照せずに一括処理できるよう互換性を保つための保存処理です。
        try:
            if isinstance(state, dict):
                state.setdefault("all", {})
                state["all"]["information"] = combined
            else:
                try:
                    src_all = SourceState(
                        acid=getattr(state, "acid", "") or "",
                        information=combined,
                    )
                except Exception:
                    from typing import cast

                    tmp = type("Tmp", (), {})()
                    src_all = cast(SourceState, tmp)
                    src_all.acid = getattr(state, "acid", "") or ""
                    src_all.information = combined
                setattr(state, "all", src_all)
        except Exception as e:
            logger.warning(
                log_id=MessageIDs.PARSE_FOR_PROMPT_ERROR,
                message=get_message_short(MessageIDs.PARSE_FOR_PROMPT_ERROR),
                message_detail="parse_for_prompt: state.all の設定に失敗しました",
                error=e,
            )

        # history の LLM 用整形結果は state.history.information_prompt に保存しておく
        try:
            if isinstance(state, dict):
                state.setdefault("history", {})
                state["history"]["information_prompt"] = parsed_history
            else:
                try:
                    hist = getattr(state, "history", None)
                    if hist is None:
                        try:
                            hist = SourceState(
                                acid=getattr(state, "acid", "") or "",
                                information=[],
                            )
                        except Exception:
                            from typing import cast

                            tmp = type("Tmp", (), {})()
                            hist = cast(SourceState, tmp)
                            hist.acid = getattr(state, "acid", "") or ""
                            hist.information = []
                        setattr(state, "history", hist)

                    try:
                        setattr(hist, "information_prompt", parsed_history)
                        setattr(state, "history", hist)
                    except Exception:
                        pass
                except Exception:
                    pass
        except Exception as e:
            logger.warning(
                log_id=MessageIDs.PARSE_FOR_PROMPT_ERROR,
                message=get_message_short(MessageIDs.PARSE_FOR_PROMPT_ERROR),
                message_detail="parse_for_prompt: history.information_prompt の保存に失敗しました",
                error=e,
            )

        logger.info(
            log_id=MessageIDs.WORKFLOW_PARSE_FOR_PROMPT_COMPLETE,
            message=get_message_short(MessageIDs.WORKFLOW_PARSE_FOR_PROMPT_COMPLETE),
            message_detail="parse_for_prompt: 取得情報のプロンプト用解析が完了しました",
        )
        return state

    except Exception as e:
        logger.error(
            type="error",
            log_id=MessageIDs.PARSE_FOR_PROMPT_ERROR,
            message=get_message_short(MessageIDs.PARSE_FOR_PROMPT_ERROR),
            message_detail="parse_for_prompt: 未知のエラーが発生しました",
            error=e,
        )
        return state