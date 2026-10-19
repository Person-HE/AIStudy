"""points 答疑 SSE（T-044；契约 §5 GET /points/{lp_id}/qa，非 POST /lessons——B2.9）。

流式帧序（SSE 三帧型）：
- in_scope：`event:token`×N → `event:done{conversation_id:int}`；
  conversation_id = 本轮 assistant 行 id（ai_conversation user+ai 两行同 session_id 成组）。
- 超范围：`event:error{code:"OUT_OF_KB_SCOPE", message, suggestions:[{kb_id,name}]}`
  （#24；帧为契约形态 TOP 层 suggestions，不走 AppError.to_body 的 details 兜底）。
- AI 不可达/超时：`AppError.to_sse_event()`（流建立后错误在 SSE 通道收口——rule 6）。

范围判定（rule 2）：本地启发式（问题与 lp.title/kp.title/kp.summary/lp.content 的
中文 2-gram 相交）命中→直接放行不调 AI；miss→非流式 classify 一次
（KbScopeDecision{in_scope}，purpose=qa，schema 结构化输出）。out_of_scope →
不落任何 ai_conversation 行（rule 3：「不落 assistant 越界内容」——user 行也不落）。

并发（rule 5）：进程内 set 锁同 lp 仅一条 QA 流，复入→409 QA_CONCURRENT(#48)，
preflight 在流建立前同步判定（404 #30 / 409 #48 走标准 JSON 面）。
transcript 截断同 T-022（QA_CONTENT_MAX=2000 → sha256 hash+尾 1500）。
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from pydantic import BaseModel

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.config import constants
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

CONTENT_MAX = constants.QA_CONTENT_MAX  # 落库截断阈值（rule 4「同 T-022」）
_TAIL_KEEP = constants.QA_TAIL_KEEP
_PROMPT_CTX_MAX = constants.QA_PROMPT_CTX_MAX  # 讲解原文送 LLM 节选（疑答面）
_SUGGEST_LIMIT = constants.QA_SUGGEST_KB_LIMIT  # 建议库上限（建议切换/新建，排除当前库）

# 同 lp 并发锁（进程内；v1 单机单用户单进程，跨进程粒度不承担——§1 无集群部署）
_QA_ACTIVE: set[int] = set()
_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


# --------------------------------------------------------------------------- #
# ai_conversation 落库（role 'ai' 为 CHECK 枚举值；ref_type/ref_id 按契约）
# --------------------------------------------------------------------------- #
def _store_content(text: str) -> str:
    """超长截断存 hash+尾部（T-022 规则同款逻辑，独立于 diagnostics 模块复用语义）。"""
    if len(text) <= CONTENT_MAX:
        return text
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"[truncated sha256={digest} len={len(text)}]\n…{text[-_TAIL_KEEP:]}"


async def _insert_row(session_id: str, lp_id: int, role: str, content: str) -> int:
    cur = await db.execute(
        "INSERT INTO ai_conversation "
        "(user_id, session_id, ref_type, ref_id, role, content, created_at) "
        "VALUES (:user_id, :sid, 'learning_point', :ref, :role, :content, :now)",
        {"sid": session_id, "ref": lp_id, "role": role,
         "content": _store_content(content), "now": _utc_now()},
    )
    return int(cur.lastrowid)


# --------------------------------------------------------------------------- #
# 上下文装载与本地启发式（rule 2 第一段）
# --------------------------------------------------------------------------- #
async def _load_ctx(lp_id: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT lp.id, lp.title, lp.content, kp.title AS kp_title, kp.summary, "
        "kb.id AS kb_id, kb.name AS kb_name "
        "FROM learning_point lp "
        "JOIN knowledge_point kp ON kp.id = lp.kp_id "
        "JOIN knowledge_base kb ON kb.id = kp.kb_id "
        "WHERE lp.id = :lp AND lp.user_id = :user_id AND lp.deleted_at IS NULL",
        {"lp": lp_id},
    )
    if row is None:
        raise AppError(ErrorCode.LP_NOT_FOUND, details={"lp_id": lp_id})
    return dict(row)


def _ngrams(text: str, n: int = 2) -> set[str]:
    """中文连续 n-gram（空白/标点剥离；短于 n 的串返回空集——单字问句交由 AI classify）。"""
    cleaned = re.sub(r"[\s，。？！?!.,;；:：'\"`~\\/\-—（）()\[\]{}<>《》《》|·…]", "", text)
    return {cleaned[i : i + n] for i in range(len(cleaned) - n + 1)} if len(cleaned) >= n else set()


def _local_scope_hit(q: str, ctx: dict[str, Any]) -> bool:
    """启发式：问题 2-gram 与小点标题/要点摘要/讲解原文（截 2000）2-gram 相交 ≥1 即放行。"""
    grams: set[str] = set()
    grams |= _ngrams(ctx.get("title") or "")
    grams |= _ngrams(ctx.get("kp_title") or "")
    grams |= _ngrams(ctx.get("summary") or "")
    grams |= _ngrams((ctx.get("content") or "")[:CONTENT_MAX])
    return bool(_ngrams(q) & grams)


# --------------------------------------------------------------------------- #
# 范围 classify（非流式一次，schema 结构化输出——rule 2 第二段）
# --------------------------------------------------------------------------- #
class KbScopeDecision(BaseModel):
    """QA 范围分类输出（rule 2：不确定时 AI 分类；{in_scope:boolean}）。"""

    in_scope: bool


async def _ai_classify(q: str, ctx: dict[str, Any]) -> KbScopeDecision:
    prompt = (
        "本次是范围分类任务：判断用户问题是否属于下方知识库内容范围，"
        "仅输出 JSON {\"in_scope\": true|false}，true=在范围内，false=超出范围。"
        f"\n当前知识库：{ctx.get('kb_name')}\n"
        f"小点标题：{ctx.get('title')}\n"
        f"小点讲解原文（节选）：{(ctx.get('content') or '')[:_PROMPT_CTX_MAX]}"
        f"\n用户问题：{q}"
    )
    resp = await call_llm(
        Purpose.QA, [{"role": "user", "content": prompt}], schema=KbScopeDecision
    )
    return resp.parsed  # type: ignore[return-value]


async def _suggest_kbs(exclude_kb_id: int) -> list[dict[str, Any]]:
    """建议库列表（建议切换/新建；排除当前库，≤_SUGGEST_LIMIT 条，新→旧）。"""
    rows = await db.q(
        "SELECT id AS kb_id, name FROM knowledge_base "
        "WHERE user_id = :user_id AND deleted_at IS NULL AND id <> :cur "
        "ORDER BY id DESC LIMIT :lim",
        {"cur": exclude_kb_id, "lim": _SUGGEST_LIMIT},
    )
    return [{"kb_id": r["kb_id"], "name": r["name"]} for r in rows]


def _out_of_scope_frame(suggestions: list[dict[str, Any]]) -> str:
    """#24 契约形态帧（suggestions 为帧顶层字段；message=error-handling §2 文案）。"""
    code = ErrorCode.OUT_OF_KB_SCOPE
    return (
        "event: error\ndata: "
        + json.dumps(
            {"code": code.name, "message": code.message, "suggestions": suggestions},
            ensure_ascii=False,
        )
        + "\n\n"
    )


# --------------------------------------------------------------------------- #
# 流建立前预检（rule 6-①：lp 不存在 404 在 StreamingResponse 之前收 JSON 面）
# --------------------------------------------------------------------------- #
async def qa_preflight(lp_id: int) -> dict[str, Any]:
    """存在性（404 #30）＋同 lp 并发（409 #48）检查并登记活动流；返回上下文 ctx。"""
    ctx = await _load_ctx(lp_id)  # 不存在/软删 → 404 #30
    if lp_id in _QA_ACTIVE:
        raise AppError(ErrorCode.QA_CONCURRENT, details={"lp_id": lp_id})
    _QA_ACTIVE.add(lp_id)
    return ctx


def qa_release(lp_id: int) -> None:
    _QA_ACTIVE.discard(lp_id)


# --------------------------------------------------------------------------- #
# 主流（in_scope → token×N → done；错误 → error 帧）
# --------------------------------------------------------------------------- #
async def ask_gen(lp_id: int, q: str, ctx: dict[str, Any]) -> AsyncIterator[str]:
    """SSE 生成器主体（调用方先经 qa_preflight 取 ctx；本函数 finally 释放锁）。"""
    try:
        if not _local_scope_hit(q, ctx):
            verdict = await _ai_classify(q, ctx)
            if not verdict.in_scope:
                suggestions = await _suggest_kbs(int(ctx["kb_id"]))
                yield _out_of_scope_frame(suggestions)
                return
        session_id = uuid.uuid4().hex
        await _insert_row(session_id, lp_id, "user", q)
        user_text = (
            f"当前小点：{ctx.get('title')}\n"
            f"要点摘要：{ctx.get('summary') or '（无）'}\n"
            f"讲解原文（节选）：{(ctx.get('content') or '')[:_PROMPT_CTX_MAX]}\n"
            f"\n我的问题：{q}"
        )
        stream = await call_llm(
            Purpose.QA, [{"role": "user", "content": user_text}], stream=True
        )
        pieces: list[str] = []
        async for tok in stream:
            pieces.append(tok)
            yield f"event: token\ndata: {json.dumps({'t': tok}, ensure_ascii=False)}\n\n"
        answer = "".join(pieces)
        if not answer.strip():
            raise AppError(ErrorCode.AI_OUTPUT_INVALID)
        conv_id = await _insert_row(session_id, lp_id, "ai", answer)
        yield (
            "event: done\ndata: "
            + json.dumps({"conversation_id": conv_id}, ensure_ascii=False)
            + "\n\n"
        )
    except AppError as exc:
        # 流建立后的失败在 SSE 通道收口（rule 6-②/#21/#22：HTTP 状态已是 200）
        yield exc.to_sse_event()
    finally:
        qa_release(lp_id)
