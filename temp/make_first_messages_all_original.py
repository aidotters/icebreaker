from __future__ import annotations

"""初発話一括生成ノード実装

全ての情報ソース（プロフィール・属性・ダイス・履歴）を集約し、LLMを用いて初発話候補を生成・正規化・保存するノードの実装。

functions:
    - generate_candidates_for_prompt : LLMを複数回呼び出して候補メッセージを生成する
    - extract_profile_info : profile情報を安全に抽出する
    - extract_attributes_info : attributes情報を安全に抽出する
    - extract_dice_info : dice情報を安全に抽出する
    - extract_history_info : history情報を安全に抽出する
    - extract_character_settings : character_settingsを安全に抽出する
    - prepare_prompt_information : 各種情報を抽出・要約・正規化しプロンプト生成用情報をまとめる
    - make_first_message_all : 全ソースを集約しLLMで発話候補を生成・保存するノード本体
    - normalize_candidates : LLM出力候補を正規化しJSON形式に変換する
    - save_candidates_to_state : 生成候補をstateに保存し互換性を保つ
"""

import asyncio
import json
from typing import Optional

import aiohttp
from fastapi import HTTPException
from src.api.v1.schemas import FirstMessagesState, SourceState

# 既存の候補生成ヘルパを再利用
# from src.api.v1.services.nodes.make_first_message import generate_candidates_for_prompt
# プリセット読み込み（フォールバック先）
# parse_info から人間向け summary を取得するユーティリティ
from src.api.v1.services.prompts.parse_info import (
    parse_dice,
    parse_longterm_memory,
    parse_user_profile,
)
from src.utils.logger import get_logger
from src.utils.logging.message_catalog import get_message_short
from src.utils.logging.message_ids import MessageIDs

from src.api.v1.config import Settings, get_settings
from src.api.v1.services.constants import (
    TOP_N_DICE,
    TOP_N_USER_PROFILE,
)
from src.api.v1.services.prompts import build_prompt

logger = get_logger(__name__)


async def generate_candidates_for_prompt(
    session,
    prompt,
    cfg: Settings,
    model_name,
    tasks: int = 1,
    source: Optional[str] = None,
):
    """
    LLMを複数回呼び出して候補メッセージを生成します（tasks回）。
    フラットな list[str] を返します。

    ロバスト性:
    - 各呼び出しでの失敗を収集し、未取得のタスク例外を回避します。
    - すべてのLLM呼び出しが例外を発生させた（使用可能な候補がない）場合、
      空のリストを静かに返すのではなく上流のエラーとして通知し、
      呼び出し元やテストが「候補が生成されなかった」ことと
      「上流の障害」を区別できるようにします。
    """
    from fastapi import HTTPException

    candidates: list[str] = []
    had_exception = False

    # LLM_TYPEに基づいてLLMクライアントを取得
    # factoryのimportは遅延実行（テストでfactory.get_llm_clientをモンキーパッチ可能にするため）
    from src.api.v1.infra import factory as _factory

    client = _factory.get_llm_client()

    async def _single_call():
        nonlocal had_exception
        try:
            # client.generate(prompt, model_name)を呼び出し、List[str]を返す
            msgs = await client.generate(prompt, model_name)
            logger.debug(
                log_id=MessageIDs.EXECUTE_LLM_COMPLETE,
                message=get_message_short(MessageIDs.EXECUTE_LLM_COMPLETE),
                message_detail=f"generate_candidates_for_prompt - LLM 応答受領（候補数: {len(msgs) if msgs is not None else 0}）",
            )
            texts = msgs or []
            logger.debug(
                log_id=MessageIDs.EXECUTE_LLM_COMPLETE,
                message=get_message_short(MessageIDs.EXECUTE_LLM_COMPLETE),
                message_detail=f"generate_candidates_for_prompt - 抽出テキスト取得（候補数: {len(texts)}）:\n"
                + str(texts[:200]),
            )
            return texts or []
        except Exception as e:
            # 上流のLLM呼び出しが失敗した場合に記録し、他のタスクを継続するため空リストを返す
            had_exception = True
            logger.error(
                type="error",
                log_id=MessageIDs.EXECUTE_LLM_ERROR,
                message=get_message_short(MessageIDs.EXECUTE_LLM_ERROR),
                message_detail="generate_candidates_for_prompt で LLM 呼び出し中にエラーが発生しました",
                error=e,
            )
            return []

    tasks_list = [asyncio.create_task(_single_call()) for _ in range(tasks)]
    results = await asyncio.gather(*tasks_list, return_exceptions=True)

    for res in results:
        if isinstance(res, Exception):
            # 防御的対応: _single_callから予期せぬ例外が返された場合
            logger.error(
                type="error",
                log_id=MessageIDs.EXECUTE_LLM_ERROR,
                message=get_message_short(MessageIDs.EXECUTE_LLM_ERROR),
                message_detail="LLM タスクから予期せぬ例外が返されました",
                error=res,
            )
            had_exception = True
            continue
        if isinstance(res, list):
            candidates.extend(res)

    # If all calls failed (no candidates and we observed exceptions), propagate as upstream error.
    if had_exception and len(candidates) == 0:
        logger.error(
            type="error",
            log_id=MessageIDs.EXECUTE_LLM_ERROR,
            message=get_message_short(MessageIDs.EXECUTE_LLM_ERROR),
            message_detail="generate_candidates_for_prompt の全ての LLM 呼び出しが失敗しました（上流エラー）",
            extras={"source": source},
        )
        raise HTTPException(
            status_code=500,
            detail={"kind": "upstream_error", "message": "Failed to call LLM"},
        )

    logger.info(
        log_id=MessageIDs.EXECUTE_LLM_COMPLETE,
        message=get_message_short(MessageIDs.EXECUTE_LLM_COMPLETE),
        message_detail=f"generate_candidates_for_prompt の完了: {len(candidates)}件の候補",
    )
    return candidates


def extract_profile_info(state):
    """profile情報を安全に抽出し返す"""
    if isinstance(state, dict):
        return state.get("profile", {}).get("information", {})
    try:
        return getattr(getattr(state, "profile", None), "information", {})
    except Exception:
        return {}


def extract_attributes_info(state):
    """attributes情報を安全に抽出し返す"""
    if isinstance(state, dict):
        return state.get("attributes", {}).get("information", {})
    try:
        return getattr(getattr(state, "attributes", None), "information", {})
    except Exception:
        return {}


def extract_dice_info(state):
    """dice情報を安全に抽出し返す"""
    if isinstance(state, dict):
        return state.get("dice", {}).get("information", {})
    try:
        return getattr(getattr(state, "dice", None), "information", {})
    except Exception:
        return {}


def extract_history_info(state):
    """history情報（information_prompt優先）を安全に抽出し返す"""
    try:
        if isinstance(state, dict):
            hsrc = state.get("history", {})
            if isinstance(hsrc, dict):
                return hsrc.get("information_prompt") or hsrc.get("information") or []
            else:
                return (
                    getattr(hsrc, "information_prompt", None)
                    or getattr(hsrc, "information", [])
                    if hsrc is not None
                    else []
                )
        else:
            hsrc = getattr(state, "history", None)
            return (
                getattr(hsrc, "information_prompt", None)
                or getattr(hsrc, "information", [])
                if hsrc is not None
                else []
            )
    except Exception:
        return []


def extract_character_settings(state):
    """agent.character_settingsを安全に抽出し返す"""
    try:
        if isinstance(state, dict):
            agent = state.get("agent", {}) or {}
            return agent.get("character_settings", "")
        else:
            agent = getattr(state, "agent", None)
            if isinstance(agent, dict):
                return agent.get("character_settings", "")
            return getattr(agent, "character_settings", "") if agent is not None else ""
    except Exception:
        return ""


def prepare_prompt_information(state):
    """
    各種情報抽出・要約・正規化を行い、プロンプト生成に必要な情報をまとめて返す
    Returns:
        dict: {
            "combined": ...,
            "character_settings": ...,
            "num_topics": ...,
            "username_for_placeholder": ...,
            "prompt_user_name": ...
        }
    """
    profile_info = extract_profile_info(state)
    attributes_info = extract_attributes_info(state)
    dice_info = extract_dice_info(state)
    history_info = extract_history_info(state)
    character_settings = extract_character_settings(state)

    # parse_info を使って profile / dice の human-friendly summary を作成
    try:
        parsed_profile = parse_user_profile(
            profile_info or {}, top_n=TOP_N_USER_PROFILE
        )
        profile_summary = parsed_profile.get("summary", "")
    except Exception:
        profile_summary = ""

    try:
        parsed_dice = parse_dice(dice_info or {}, top_n=TOP_N_DICE)
        dice_summary = parsed_dice.get("summary", "")
    except Exception:
        dice_summary = ""

    # history は parse_info.parse_longterm_memory で LLM に渡しやすい形式へ正規化
    try:
        agent = None
        agent_id = None
        if isinstance(state, dict):
            agent = state.get("agent", {}) or {}
            agent_id = agent.get("agent_id") or agent.get("id")
        else:
            agent = getattr(state, "agent", None)
            agent_id = getattr(agent, "agent_id", None) or getattr(agent, "id", None)
        parsed_history = parse_longterm_memory(history_info or [], agent_id=agent_id)
    except Exception:
        parsed_history = []

    username_for_placeholder = (
        attributes_info.get("username", "") if isinstance(attributes_info, dict) else ""
    )

    combined = {
        "profile": profile_summary,
        "profile_summary": profile_summary,
        "attributes": attributes_info or {},
        "dice": dice_summary,
        "dice_summary": dice_summary,
        "history": parsed_history,
        "history_raw": history_info or [],
    }

    # num_topics: "all" が定義されていればそれを優先、無ければ 3 を使用
    try:
        from src.api.v1.services.constants import FIRST_MESSAGES_GENERATE_COUNT

        num_topics = FIRST_MESSAGES_GENERATE_COUNT
    except Exception:
        num_topics = 3

    # user_name（プロンプト用）を抽出
    if isinstance(state, dict):
        prompt_user_name = state.get("user_name", "")
    else:
        prompt_user_name = getattr(state, "user_name", "")

    return {
        "combined": combined,
        "character_settings": character_settings,
        "num_topics": num_topics,
        "username_for_placeholder": username_for_placeholder,
        "prompt_user_name": prompt_user_name,
    }


async def make_first_message_all(
    cfg, state: FirstMessagesState, source: str
) -> FirstMessagesState:
    """
    すべてのソース(profile, attributes, dice, history)を集約して
    LLM に発話候補を生成させるノード。

    挙動:
      - state の各ソースから information を安全に取得して combined dict を構成する
      - build_prompt(source="all", information=combined, ...) を呼び出しプロンプトを作成する
      - 既存の generate_candidates_for_prompt を使って LLM を呼ぶ
      - 生成候補を正規化して state.all（SourceState 相当）に保存する
      - 互換性確保のため、各 src_state.candidates にも同じ候補を設定する
    """

    timeout = aiohttp.ClientTimeout(total=get_settings().TOTAL_TIMEOUT_SEC)

    # SSL 検証スキップ設定を既存方式に合わせる
    skip_ssl_verify = getattr(cfg, "LLM_SKIP_SSL_VERIFY", False)
    ssl_verify = False if skip_ssl_verify else True

    logger.info(
        log_id=MessageIDs.WORKFLOW_MAKE_FIRST_MESSAGE_START,
        message=get_message_short(MessageIDs.WORKFLOW_MAKE_FIRST_MESSAGE_START),
        message_detail="make_first_message_allの開始",
        extras={"source": source},
    )

    async with aiohttp.ClientSession(
        timeout=timeout, connector=aiohttp.TCPConnector(ssl=ssl_verify)
    ) as session:
        try:
            prompt_info = prepare_prompt_information(state)
            combined = prompt_info["combined"]
            character_settings = prompt_info["character_settings"]
            num_topics = prompt_info["num_topics"]
            _username_for_placeholder = prompt_info["username_for_placeholder"]
            prompt_user_name = prompt_info["prompt_user_name"]

            prompt = build_prompt(
                source="all",
                information=combined,
                character_settings=character_settings,
                num_topics=num_topics if isinstance(num_topics, int) else None,
                user_name=prompt_user_name,
            )

            if not prompt or not isinstance(prompt, str) or prompt.strip() == "":
                logger.warning(
                    log_id=MessageIDs.GENERAL_WARNING,
                    message=get_message_short(MessageIDs.GENERAL_WARNING),
                    message_detail="プロンプトが空のため既定のフォールバックを使用します",
                )
                prompt = "総合的な取得情報をもとに話題候補を生成してください。"

            # 既存のヘルパで LLM 呼び出し（tasks=1 をデフォルトとする）
            # デバッグ用: プロンプト内容を出力（日本語コメント）
            logger.info(
                log_id=MessageIDs.GENERAL_INFO,
                message=get_message_short(MessageIDs.GENERAL_INFO),
                message_detail=f"LLMプロンプト（source=all): {prompt[:300]}",
            )
            # ログ取得用にプロンプト全体の「取得情報」セクションだけを抜き出して表示
            try:
                import re

                start_match = re.search(r"(?m)^\s*#\s*取得情報\b", prompt)
                if start_match:
                    start_pos = start_match.start()
                    wa_next = re.search(r"(?m)^\s*#\s*ワナビー", prompt[start_pos:])
                    if wa_next:
                        end_pos = start_pos + wa_next.start()
                    else:
                        next_hdr = re.search(r"(?m)^\s*#\s", prompt[start_pos + 1 :])
                        if next_hdr:
                            end_pos = start_pos + 1 + next_hdr.start()
                        else:
                            end_pos = len(prompt)
                    info_section = prompt[start_pos:end_pos].strip()
                    logger.debug(
                        log_id=MessageIDs.GENERAL_INFO,
                        message=get_message_short(MessageIDs.GENERAL_INFO),
                        message_detail=f"LLMプロンプト（取得情報部分）:\n{info_section}",
                    )
            except Exception as e:
                logger.warning(
                    log_id=MessageIDs.GENERAL_UNEXPECTED_ERROR,
                    message=get_message_short(MessageIDs.GENERAL_UNEXPECTED_ERROR),
                    message_detail="LLMプロンプト（取得情報部分）の抽出に失敗しました",
                    error=e,
                )

            # デバッグ用: state の identity と trace 値を出力して重複呼び出しやトレースを追跡可能にする（日本語コメント）
            try:
                trace_val = None
                try:
                    if isinstance(state, dict):
                        trace_val = state.get("trace_run_uuid")
                    else:
                        trace_val = getattr(state, "trace_run_uuid", None)
                except Exception:
                    trace_val = None
                logger.debug(
                    log_id=MessageIDs.WORKFLOW_MAKE_FIRST_MESSAGE_START,
                    message=get_message_short(
                        MessageIDs.WORKFLOW_MAKE_FIRST_MESSAGE_START
                    ),
                    message_detail=f"generate_candidates_for_prompt を呼び出します: state_id={id(state)}, trace_run_uuid={trace_val}",
                )
            except Exception as e:
                logger.error(
                    type="error",
                    log_id=MessageIDs.GENERATE_UNEXPECTED_ERROR,
                    message=get_message_short(MessageIDs.GENERATE_UNEXPECTED_ERROR),
                    message_detail="make_first_message_all: failed to log LLM invocation trace",
                    error=e,
                )

            try:
                raw_candidates = await generate_candidates_for_prompt(
                    session,
                    prompt,
                    cfg,
                    get_settings().LLM_MODEL_NAME,
                    tasks=1,
                    source="all",
                )
                candidates_json, jsonl_lines = normalize_candidates(
                    raw_candidates, _username_for_placeholder
                )
                return save_candidates_to_state(
                    state, candidates_json, combined, jsonl_lines
                )
            except Exception as e:
                logger.error(
                    type="error",
                    log_id=MessageIDs.GENERATE_UNEXPECTED_ERROR,
                    message=get_message_short(MessageIDs.GENERATE_UNEXPECTED_ERROR),
                    message_detail="make_first_message_all: LLM call failed or state保存失敗",
                    error=e,
                )
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to generate or persist first messages for all: {e}",
                )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                type="error",
                log_id=MessageIDs.GENERATE_UNEXPECTED_ERROR,
                message=get_message_short(MessageIDs.GENERATE_UNEXPECTED_ERROR),
                message_detail="make_first_message_all: unexpected error",
                error=e,
            )
            raise HTTPException(
                status_code=500, detail=f"Failed to make first messages (all): {e}"
            ) from e


def normalize_candidates(raw_candidates, username_for_placeholder):
    """LLM出力候補を正規化し、(candidates_json, jsonl_lines)を返す

    - topic抽出
    - realtime判定
    - ニックネームプレースホルダ注入
    """
    import re

    from src.utils.nickname_resolver import inject_placeholder_into_message

    def extract_topic(message: str) -> str:
        words = re.findall(r"\w+", message)
        return words[0] if words else ""

    def judge_realtime(message: str) -> bool:
        realtime_keywords = [
            "今日",
            "明日",
            "天気",
            "イベント",
            "旅行",
            "今",
            "週末",
            "誕生日",
        ]
        return any(k in message for k in realtime_keywords)

    candidates_json = []
    jsonl_lines = []
    for c in raw_candidates:
        if isinstance(c, dict):
            msg = c.get("message")
            msg_str = str(msg) if msg is not None else json.dumps(c, ensure_ascii=False)
        else:
            msg_str = str(c)

        # LLM 出力内のニックネームをプレースホルダに後処理置換（保存前）
        msg_str = inject_placeholder_into_message(msg_str, username_for_placeholder)

        if isinstance(c, dict):
            candidate_obj = {
                "message": msg_str,
                "topic": c.get("topic", extract_topic(msg_str)),
                "realtime": bool(c.get("realtime", judge_realtime(msg_str))),
                "source": "all",
            }
        else:
            candidate_obj = {
                "message": msg_str,
                "topic": extract_topic(msg_str),
                "realtime": judge_realtime(msg_str),
                "source": "all",
            }
        candidates_json.append(candidate_obj)
        jsonl_lines.append(json.dumps(candidate_obj, ensure_ascii=False))
    return candidates_json, jsonl_lines


def save_candidates_to_state(state, candidates_json, combined, jsonl_lines):
    """stateに候補・情報を保存し、互換性を保つ"""
    try:
        if isinstance(state, dict):
            state.setdefault("all", {})
            state["all"]["candidates"] = candidates_json
            state["all"]["information"] = combined
            state["jsonl_output"] = "\n".join(jsonl_lines)
            logger.info(
                log_id=MessageIDs.WORKFLOW_MAKE_FIRST_MESSAGE_COMPLETE,
                message=get_message_short(
                    MessageIDs.WORKFLOW_MAKE_FIRST_MESSAGE_COMPLETE
                ),
                message_detail="make_first_message_all: 生成された候補を state に保存しました",
                extras={"candidates_count": len(candidates_json)},
            )
            return state
        else:
            try:
                src_all = SourceState(
                    acid=getattr(state, "acid", "") or "", information=combined
                )
            except Exception:
                from typing import cast

                tmp = type("Tmp", (), {})()
                src_all = cast(SourceState, tmp)
                src_all.acid = getattr(state, "acid", "") or ""
                src_all.information = combined

            try:
                src_all.candidates = candidates_json
            except Exception:
                pass

            setattr(state, "all", src_all)
            logger.info(
                log_id=MessageIDs.WORKFLOW_MAKE_FIRST_MESSAGE_COMPLETE,
                message=get_message_short(
                    MessageIDs.WORKFLOW_MAKE_FIRST_MESSAGE_COMPLETE
                ),
                message_detail="make_first_message_all: 生成された候補を state に保存しました（SourceState オブジェクト）",
                extras={"candidates_count": len(candidates_json)},
            )
            return state
    except Exception as e:
        logger.error(
            type="error",
            log_id=MessageIDs.GENERATE_UNEXPECTED_ERROR,
            message=get_message_short(MessageIDs.GENERATE_UNEXPECTED_ERROR),
            message_detail="make_first_message_all: failed to persist generated candidates",
            error=e,
        )
        raise HTTPException(
            status_code=500, detail="Failed to persist generated candidates"
        )