"""check answers（T-053 客观题/游戏作答通道；契约 §6、B17.7、B4）。

映射表（05-checking-domain.md T-053 业务规则→实现位置）：
- 规则 1：POST /checks/{check_id}/answers body {qid, answer_index}（非 {question_id,
  payload}——B17.7）；201 {check_id, qid, correct, turn_index}；correct=服务端比对
  check_session.content 内判定键（游戏即时反馈面）。
- 规则 2：session 必须 running 且 mode∈{quiz, game}（socratic/feynman 走 turns——
  mode 不符 422 #1，CHECK_MODE_MISMATCH 复用 B13#14）；qid 不在已下发题集→422 #1；
  检不存在→404 #26；aborted→409 #27；finished→409 #50（turns 同款收口）。
- 规则 3：重复 qid 覆盖式幂等——以最后一次为准，transcript 该项原位替换
  （不新增条目、不重复计分、保留原 turn_index）。
- 规则 4：作答累计追加到 check_session.transcript JSON（[{qid, answer_index, correct,
  turn_index}]——复用设计已有列，无自造 answers/score_draft 列，B4）；
  不触发状态迁移（判定只在 T-054 complete）。
- 规则 5：判定键 answer_index 只存 content 不下发（T-051 已剥；此处只读比对）。
"""
from __future__ import annotations

import json
from typing import Any

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_ANSWER_MODES = ("quiz", "game")
_ANSWER_RANGE_MSG = "answer_index 超出该题选项范围"


async def _session_with_content(check_id: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT id, lp_id, mode, status, content, transcript FROM check_session "
        "WHERE id = :cid AND user_id = :user_id AND deleted_at IS NULL",
        {"cid": check_id},
    )
    if row is None:
        raise AppError(ErrorCode.CHECK_NOT_FOUND, details={"check_id": check_id})  # #26
    return dict(row)


def _load_content(row: dict[str, Any]) -> dict[str, Any]:
    try:
        obj = json.loads(row["content"])
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:  # pragma: no cover - 落库由 T-051 同函数生成
        return {}


def _load_transcript(row: dict[str, Any]) -> list[dict[str, Any]]:
    if not row["transcript"]:
        return []
    try:
        arr = json.loads(row["transcript"])
        return arr if isinstance(arr, list) else []
    except json.JSONDecodeError:  # pragma: no cover - 落库由本模块生成
        return []


async def submit_answer(check_id: int, qid: str, answer_index: int) -> dict[str, Any]:
    """规则 1~4；返回 201 契约体（router 固定 201——幂等覆盖也 201 同面）。"""
    row = await _session_with_content(check_id)
    if row["status"] == "aborted":
        raise AppError(ErrorCode.CHECK_ABORTED, details={"check_id": check_id})  # #27
    if row["status"] == "finished":
        raise AppError(ErrorCode.CHECK_NOT_RUNNING, details={"check_id": check_id})  # #50
    if row["mode"] not in _ANSWER_MODES:
        raise AppError(  # #1（CHECK_MODE_MISMATCH 复用 B13#14 语义；对话检走 turns）
            ErrorCode.VALIDATION_ERROR,
            message="该检验模式不走客观题作答通道",
            details={"check_id": check_id, "mode": row["mode"]},
        )

    content = _load_content(row)
    questions = content.get("questions") or []
    q = next((x for x in questions if x.get("qid") == qid), None)
    if q is None:
        raise AppError(  # 题集外 qid（前端预拦截 T-057 + 后端 422 面）
            ErrorCode.VALIDATION_ERROR,
            message="题目编号不在本次检验题集内",
            details={"check_id": check_id, "qid": qid},
        )
    if answer_index < 0 or answer_index >= len(q.get("options", [])):
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            message=_ANSWER_RANGE_MSG,
            details={"check_id": check_id, "qid": qid, "options": len(q.get("options", []))},
        )

    correct = int(q["answer_index"]) == int(answer_index)
    transcript = _load_transcript(row)
    existing = next((x for x in transcript if x.get("qid") == qid), None)
    if existing is not None:  # 规则 3：覆盖式幂等（原位替换，不重复计分）
        turn_index = int(existing["turn_index"])
        existing["answer_index"] = int(answer_index)
        existing["correct"] = bool(correct)
    else:
        turn_index = len(transcript) + 1
        transcript.append(
            {"qid": qid, "answer_index": int(answer_index), "correct": bool(correct),
             "turn_index": turn_index}
        )

    cur = await db.execute(
        "UPDATE check_session SET transcript = :t "
        "WHERE id = :cid AND user_id = :user_id AND status = 'running'",
        {"t": json.dumps(transcript, ensure_ascii=False), "cid": check_id},
    )
    if cur.rowcount != 1:  # 并发窗口（恰被 complete/abort）→ 回落结束面
        raise AppError(ErrorCode.CHECK_NOT_RUNNING, details={"check_id": check_id})

    return {
        "check_id": check_id,
        "qid": qid,
        "correct": correct,
        "turn_index": turn_index,
    }
