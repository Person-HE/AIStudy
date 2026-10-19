"""diagnostics service（T-021 规则 1~7；T-022 规则 1~5）。

流程（flows §3）：POST /diagnostics 建会话+首问（决策点①）→ turns 循环（追问澄清
或出测试题）→ complete（决策点② 水平评估，tx 内落 diagnostic_result 并同事务绑定
ai_conversation.ref_id）→ latest 查询最近结果。

实现口径（REGISTRY 已登记的偏差）：
- ai_conversation.role 取迁移 CHECK 枚举值 'ai'（任务原文"assistant"为字面漂移）。
- 会话期 ref_id=0 占位、ref_type='diagnosis'（T-021 规则 2；complete 时同 tx 绑定）。
- purpose=diagnose 的用途语义由 ai_call_log.purpose 承载（ai_conversation 无 purpose 列）。
- 决策点①输出为结构化判定（kind+test 须同帧给出），故 turns 走非流式 schema 调用，
  SSE token 帧由服务端按问题文本回放（契约 §2 线格式不变：token×N→done）。
- 超长内容（>2000）截断存"hash+尾部"（T-021 规则 2），格式见 _store_content。
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.diagnostics.schema import (
    CompleteIn,
    LevelAssessment,
    TestAnswerIn,
    TurnDecision,
)

CONTENT_MAX = 2000  # ai_conversation.content 截断阈值（T-021 规则 2）
_TAIL_KEEP = 1500  # 超长时保留尾部字数（前缀 hash 行后总长 ≤2000）
SSE_CHUNK = 20  # token 帧回放粒度（字符）
_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _store_content(text: str) -> str:
    """超长截断存 hash+尾部：整文 sha256 可校验，尾部保留可读语境。"""
    if len(text) <= CONTENT_MAX:
        return text
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"[truncated sha256={digest} len={len(text)}]\n…{text[-_TAIL_KEEP:]}"


async def _append_row(session_id: str, role: str, content: str) -> None:
    """会话逐条落库（ref_id=0 会话期占位，complete 事务改绑 diagnostic_result.id）。"""
    await db.execute(
        "INSERT INTO ai_conversation (user_id, session_id, ref_type, ref_id, role, content, created_at) "
        "VALUES (:user_id, :sid, 'diagnosis', 0, :role, :content, :now)",
        {"sid": session_id, "role": role, "content": _store_content(content), "now": _utc_now()},
    )


async def _session_rows(session_id: str) -> list[dict[str, Any]]:
    return await db.q(
        "SELECT id, role, content, ref_id FROM ai_conversation "
        "WHERE session_id=:sid AND user_id=:user_id AND deleted_at IS NULL ORDER BY id",
        {"sid": session_id},
    )


def _to_llm_messages(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    """会话史→LLM messages（'ai'→assistant；user 内容由 ai_core 统一 USER_DATA 包裹）。"""
    return [
        {"role": "assistant" if r["role"] == "ai" else "user", "content": r["content"]}
        for r in rows
    ]


def _decision_of(rows: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """取会话内最近一条 test_ready 决策行（content 为决策点① JSON）；无=尚未出题。"""
    for r in reversed(rows):
        if r["role"] != "ai":
            continue
        try:
            obj = json.loads(r["content"])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("kind") == "test_ready":
            return obj
    return None


async def start(goal_text: str) -> dict[str, str]:
    """规则 1：空/纯空白→#6（表单级拦截，不建会话）；成功 201+first_question（决策点①）。"""
    if not goal_text.strip():
        raise AppError(ErrorCode.DIAGNOSIS_INPUT_INSUFFICIENT)
    session_id = uuid.uuid4().hex
    await _append_row(session_id, "user", goal_text)  # 会话起点=goal_text（T-022 落库取用）
    resp = await call_llm(
        Purpose.DIAGNOSE, [{"role": "user", "content": goal_text}], schema=TurnDecision
    )
    decision: TurnDecision = resp.parsed  # type: ignore[assignment]
    await _append_row(session_id, "ai", json.dumps(decision.model_dump(), ensure_ascii=False))
    return {"session_id": session_id, "first_question": decision.question}


async def turn(session_id: str, content: str) -> TurnDecision:
    """规则 3：一轮对话评估（决策点①）。会话不存在→404 #2。"""
    rows = await _session_rows(session_id)
    if not rows:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"session_id": session_id})
    await _append_row(session_id, "user", content)
    history = await _session_rows(session_id)
    resp = await call_llm(Purpose.DIAGNOSE, _to_llm_messages(history), schema=TurnDecision)
    decision: TurnDecision = resp.parsed  # type: ignore[assignment]
    await _append_row(session_id, "ai", json.dumps(decision.model_dump(), ensure_ascii=False))
    return decision


async def turn_stream(session_id: str, content: str) -> AsyncIterator[str]:
    """规则 3 SSE 线格式（契约 §2）：token{t}×N → done{kind, test?}；错误走 error 帧。"""
    try:
        decision = await turn(session_id, content)
    except AppError as exc:
        yield exc.to_sse_event()
        return
    text = decision.question
    for i in range(0, max(len(text), 1), SSE_CHUNK):
        chunk = text[i : i + SSE_CHUNK]
        if not chunk:
            break
        yield f"event: token\ndata: {json.dumps({'t': chunk}, ensure_ascii=False)}\n\n"
    payload: dict[str, Any] = {"kind": decision.kind}
    if decision.kind == "test_ready":
        payload["test"] = [t.model_dump() for t in decision.test[:10]]  # ≤10 题（契约 §2）
    yield f"event: done\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def complete(session_id: str, answers: list[TestAnswerIn]) -> dict[str, Any]:
    """规则 4 + T-022 规则 2~4：test_ready 门禁→决策点②→tx 落库并同事务绑定 ref_id。

    已完成会话（ref_id>0）→幂等返回已存在结果（200，不新建行）。
    决策点② schema 失败→#23 在落库前抛出，不落 diagnostic_result 行、对话保留。
    """
    rows = await _session_rows(session_id)
    if not rows:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"session_id": session_id})
    bound = next((r for r in rows if r["ref_id"] and r["ref_id"] > 0), None)
    if bound is not None:  # 幂等：已绑定=会话已完成，直接回已存在结果
        existing = await db.q_one(
            "SELECT id, level_assess, score, advice FROM diagnostic_result "
            "WHERE id=:rid AND user_id=:user_id",
            {"rid": bound["ref_id"]},
        )
        if existing is not None:
            return {
                "diagnostic_id": existing["id"],
                "level_assess": existing["level_assess"],
                "score": existing["score"],
                "advice": existing["advice"],
            }
    if _decision_of(rows) is None:
        raise AppError(ErrorCode.DIAGNOSIS_NOT_READY)
    goal_text = rows[0]["content"] if rows[0]["role"] == "user" else ""
    answers_json = json.dumps(
        [a.model_dump() for a in answers], ensure_ascii=False
    )
    llm_messages = _to_llm_messages(rows) + [
        {"role": "user", "content": f"[测试作答]\n{answers_json}"}
    ]
    resp = await call_llm(Purpose.DIAGNOSE, llm_messages, schema=LevelAssessment)
    assessment: LevelAssessment = resp.parsed  # type: ignore[assignment]
    dialogue_json = json.dumps(
        [{"role": r["role"], "content": r["content"]} for r in rows], ensure_ascii=False
    )
    now = _utc_now()
    async with db.tx():
        inserted = await db.q_one(
            "INSERT INTO diagnostic_result "
            "(user_id, goal_text, dialogue, test_answers, level_assess, score, advice, created_at) "
            "VALUES (:user_id, :goal, :dialogue, :answers, :level_assess, :score, :advice, :now) "
            "RETURNING id",
            {
                "goal": goal_text,
                "dialogue": dialogue_json,
                "answers": answers_json,
                "level_assess": assessment.level_assess,
                "score": assessment.score,
                "advice": assessment.advice,
                "now": now,
            },
        )
        new_id = inserted["id"]
        await db.execute(
            "UPDATE ai_conversation SET ref_id=:rid WHERE session_id=:sid AND user_id=:user_id",
            {"rid": new_id, "sid": session_id},
        )
    return {
        "diagnostic_id": new_id,
        "level_assess": assessment.level_assess,
        "score": assessment.score,
        "advice": assessment.advice,
    }


async def latest() -> dict[str, Any]:
    """规则 5：最近一次完成的 diagnostic_result；无→404 #8。"""
    row = await db.q_one(
        "SELECT id, level_assess, score, advice, created_at FROM diagnostic_result "
        "WHERE user_id=:user_id AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
        {},
    )
    if row is None:
        raise AppError(ErrorCode.DIAGNOSTIC_NOT_FOUND)
    return {
        "diagnostic_id": row["id"],
        "level_assess": row["level_assess"],
        "score": row["score"],
        "advice": row["advice"],
        "created_at": row["created_at"],
    }


__all__ = ["start", "turn", "turn_stream", "complete", "latest", "CONTENT_MAX", "_store_content"]
