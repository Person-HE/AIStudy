"""check turns（T-052 对话检 socratic/feynman；契约 §6、B12/B17、ops §2 常量）。

映射表（05-checking-domain.md T-052 业务规则→实现位置）：
- 规则 1：POST /checks/{check_id}/turns（SSE）body {content:str(1..2000)}（B17.9 同构）；
  ai_core purpose=judge 流式（模板按 mode 分支：socratic=反问引导不直接给答案、
  feynman=复述后指出卡点——judge.txt 任务三）。
- 规则 2：SSE 帧 token{t}×N → done{turn_index, signals:{consistency, recall_completeness}}
  （B12 同构：本帧 signals 为逐轮实时信号，完整四字段判定在 T-054 complete）。
- 规则 3：引导层级——连续 2 轮用户答未命中关键词（本地启发式 consistency<阈值）→
  下一轮 hint_level+1（同 session 单调 ≤当前+1 由连击+冷却共同约束；冷却
  HINT_COOLDOWN_MS 来自 ops §2 常量表，不可配）。
- 规则 4：单 session 单在飞 turn：复入 409 CHECK_TURN_BUSY #49（预检面收 JSON）。
- 规则 5：AI 失败 → error 帧（#21/#22 契约 SSE 面），session 保持 running 可续
  （user 行保留、无 assistant 行、锁释放）。
- 规则 6：ai_conversation 逐轮落库（purpose=judge 由 ai_call_log 承载；ref_type='check'、
  ref_id=check_id、每轮 user+ai 两行同 session_id）；signals 滚动缓存落在
  check_session.judge_signals（含 turns/miss_streak/hint_level 中间态，complete 时
  聚合重写为四字段终值）。
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.config.constants import CHECK_TURN_MAX, HINT_COOLDOWN_MS
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_TURN_ACTIVE: set[int] = set()  # 单 session 单在飞（v1 单机单用户，进程内登记）
_SSE_MODES = ("socratic", "feynman")
_MISS_THRESHOLD = 0.34  # consistency 低于该值记「未命中关键词」（rule 3 连击计数）
_HINT_MAX = 3           # 提示层级封顶（防无限抬升；冷却仍按常量）
_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def _session_row(check_id: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT id, lp_id, mode, mode_source, status, judge_signals FROM check_session "
        "WHERE id = :cid AND user_id = :user_id AND deleted_at IS NULL",
        {"cid": check_id},
    )
    if row is None:
        raise AppError(ErrorCode.CHECK_NOT_FOUND, details={"check_id": check_id})  # #26
    return dict(row)


async def turns_preflight(check_id: int, content: str) -> dict[str, Any]:
    """流建立前预检（qa 同款：错误在 StreamingResponse 之前收 JSON 面）并登记在飞锁。

    - 404 #26 检不存在；409 #27 aborted；409 #50 finished（turns 只服务 running）；
    - 422 #1 对话检模式不符（quiz/game 走 /answers——T-053，B13#14 同构面）；
    - 409 #49 单 session 单在飞 turn（rule 4）。
    """
    row = await _session_row(check_id)
    if row["status"] == "aborted":
        raise AppError(ErrorCode.CHECK_ABORTED, details={"check_id": check_id})  # #27
    if row["status"] == "finished":
        raise AppError(ErrorCode.CHECK_NOT_RUNNING, details={"check_id": check_id})  # #50
    if row["mode"] not in _SSE_MODES:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,  # #1（CHECK_MODE_MISMATCH 复用 B13#14 语义）
            message="该检验模式不走对话追问通道",
            details={"check_id": check_id, "mode": row["mode"]},
        )
    if check_id in _TURN_ACTIVE:
        raise AppError(ErrorCode.CHECK_TURN_BUSY, details={"check_id": check_id})  # #49
    _TURN_ACTIVE.add(check_id)

    lp = await db.q_one(
        "SELECT lp.id, lp.title, lp.content, kp.title AS kp_title, kp.summary "
        "FROM learning_point lp JOIN knowledge_point kp ON kp.id = lp.kp_id "
        "WHERE lp.id = :lp AND lp.user_id = :user_id AND lp.deleted_at IS NULL",
        {"lp": row["lp_id"]},
    )
    rolling: dict[str, Any] = {}
    if row["judge_signals"]:
        try:
            loaded = json.loads(row["judge_signals"])
            if isinstance(loaded, dict):
                rolling = loaded
        except json.JSONDecodeError:  # pragma: no cover - 落库 JSON 由本模块生成
            rolling = {}
    return {
        "check_id": int(check_id),
        "lp_id": row["lp_id"],
        "mode": row["mode"],
        "title": lp["title"] if lp else "",
        "content": (lp["content"] or "") if lp else "",
        "kp_title": lp["kp_title"] if lp else "",
        "summary": lp["summary"] if lp else "",
        "keys": _keywords(lp["title"] if lp else "", lp["summary"] if lp else ""),
        "rolling": rolling,
        "content_len": len(content),
    }


def turn_release(check_id: int) -> None:
    _TURN_ACTIVE.discard(check_id)


async def _insert_row(session_id: str, lp_id: int, check_id: int, role: str, content: str) -> int:
    cur = await db.execute(
        "INSERT INTO ai_conversation "
        "(user_id, session_id, ref_type, ref_id, role, content, created_at) "
        "VALUES (:user_id, :sid, 'check', :ref, :role, :content, :now)",
        {"sid": session_id, "ref": check_id, "role": role, "content": content, "now": _utc_now()},
    )
    return int(cur.lastrowid)


def _keywords(title: str, summary: str) -> list[str]:
    """关键词集（标题+要点摘要词元，去重 ≥2 字，封顶 8——启发式判定键）。"""
    toks = re.split(r"[^\w\u4e00-\u9fff]+", f"{title} {summary or ''}")
    out: list[str] = []
    for t in toks:
        if len(t) >= 2 and t not in out:
            out.append(t)
        if len(out) >= 8:
            break
    return out


def _score(content: str, keys: list[str]) -> tuple[float, float]:
    """逐轮实时信号（本地启发式，确定性）：consistency=关键词命中率；
    recall_completeness=命中率×篇幅覆盖（80 字封顶）。"""
    text = content.strip()
    if not keys:
        return (1.0, 1.0) if text else (0.0, 0.0)
    hits = sum(1 for k in keys if k in text)
    ratio = hits / len(keys)
    completeness = ratio * min(1.0, len(text) / 80)
    return round(ratio, 2), round(completeness, 2)


def _cooldown_ok(last_hint_at: Any) -> bool:
    """hint 冷却（ops §2 HINT_COOLDOWN_MS 常量；R8 不可配）。"""
    if not last_hint_at:
        return True
    try:
        dt = datetime.strptime(str(last_hint_at), _ISO).replace(tzinfo=timezone.utc)
    except ValueError:  # pragma: no cover - 落库由本模块生成
        return True
    elapsed_ms = (datetime.now(timezone.utc) - dt).total_seconds() * 1000
    return elapsed_ms >= HINT_COOLDOWN_MS


async def _rolling_update(check_id: int, rolling: dict[str, Any]) -> None:
    await db.execute(
        "UPDATE check_session SET judge_signals = :js "
        "WHERE id = :cid AND user_id = :user_id AND status = 'running'",
        {"js": json.dumps(rolling, ensure_ascii=False), "cid": check_id},
    )


async def turn_gen(ctx: dict[str, Any], content: str) -> AsyncIterator[str]:
    """SSE 生成器主体（调用方先经 turns_preflight 取 ctx；本函数 finally 释放锁）。"""
    check_id = int(ctx["check_id"])
    try:
        session_id = uuid.uuid4().hex
        await _insert_row(session_id, ctx["lp_id"], check_id, "user", content)  # AI 失败 user 行保留

        rolling = dict(ctx["rolling"])
        turn_index = int(rolling.get("turns", 0)) + 1
        hint_level = int(rolling.get("hint_level", 0))
        miss_streak = int(rolling.get("miss_streak", 0))
        # 规则 3：连续 2 轮未命中 → 本轮起 hint_level+1（≤当前+1；冷却闸）
        if miss_streak >= 2 and hint_level < _HINT_MAX and _cooldown_ok(rolling.get("last_hint_at")):
            hint_level += 1
            rolling["last_hint_at"] = _utc_now()

        prompt = (
            f"具体任务：对话检追问（模式={ctx['mode']}，hint_level={hint_level}，turn={turn_index}）\n"
            f"小点标题：{ctx['title']}\n"
            f"要点摘要：{ctx['summary'] or '（无）'}\n"
            f"讲解原文（节选）：{ctx['content'][:CHECK_TURN_MAX]}\n"
            f"\n用户本轮输入：\n{content}"
        )
        try:
            stream = await call_llm(
                Purpose.JUDGE, [{"role": "user", "content": prompt}], stream=True
            )
        except AppError as exc:
            # 规则 5：AI 失败 error 帧（#21/#22），session 保持 running 可续
            yield exc.to_sse_event()
            return
        pieces: list[str] = []
        async for tok in stream:
            pieces.append(tok)
            yield f"event: token\ndata: {json.dumps({'t': tok}, ensure_ascii=False)}\n\n"
        answer = "".join(pieces)
        if not answer.strip():
            raise AppError(ErrorCode.AI_OUTPUT_INVALID)
        await _insert_row(session_id, ctx["lp_id"], check_id, "ai", answer)

        consistency, completeness = _score(content, ctx["keys"])
        if consistency < _MISS_THRESHOLD:
            miss_streak += 1
        else:
            miss_streak = 0
        rolling.update(
            {
                "turns": turn_index,
                "consistency": consistency,
                "recall_completeness": completeness,
                "miss_streak": miss_streak,
                "hint_level": hint_level,
            }
        )
        await _rolling_update(check_id, rolling)
        yield (
            "event: done\ndata: "
            + json.dumps(
                {
                    "turn_index": turn_index,
                    "signals": {
                        "consistency": consistency,
                        "recall_completeness": completeness,
                    },
                },
                ensure_ascii=False,
            )
            + "\n\n"
        )
    except AppError as exc:
        # 流建立后的失败在 SSE 通道收口（HTTP 已 200；qa 同款）
        yield exc.to_sse_event()
    finally:
        turn_release(check_id)
