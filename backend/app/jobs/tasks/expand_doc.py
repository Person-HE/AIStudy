"""expand_doc 扩写任务（T-033；flows §4 决策点④，#17/#47/#23）。

映射表（03-knowledge-domain.md T-033 业务规则→实现位置）：
- 规则 1 入口 POST /kbs/{kb_id}/expand 与 parse 完成自动接续走同一 payload {kb_id}；
  enqueue_expand() 事务内防重：同 kb 已有 pending/running expand → 返回已存在 job_id
  （API 层 map→409 EXPAND_IN_PROGRESS #47；parse 接续 map→跳过，不打断 parse job）。
- 规则 2 输入：库内 ready doc.content 全文拼接并整体截 4000 字（EXPAND_SNIPPET_LIMIT），
  经 call_llm 的 _build_messages → wrap_user_data 包裹（security §6）；focus 可选附加。
  schema ExpandOut 逐字 {docs:[{title,content}], kp_list:[{kp_title,summary,lp_list:…}]}
  （expand 非 judge 类，传 schema 走 json_mode=合法增强）。
- 规则 3 _persist() 同 tx：清上轮 ai_generated 半截（规则 5 幂等）→ 新 doc(type=ai_generated,
  status=ready) + knowledge_point(order_index=AI 顺序,summary) + learning_point
  （status=未学；est None/<3→3、>10→10——DB CHECK 口径收紧，与 R1 默认节奏 3 一致）。
- 规则 4 ≥1 守卫：kp_list 空 / 库内无 ready content → AppError(EXPAND_NO_POINT #17)；
  _persist 在 tx 内抛出 → 回滚 0 行残留；worker 通用退避重试 → 终态 failed(码名)。
- 规则 5 重试 = 再次 enqueue（API/parse 已异常防重）；半截清理在 handle 重跑头步幂等执行。
- 错误：AI 结构建模失败经 call_llm → AI_OUTPUT_INVALID(#23)（escape 至 worker 退避）；
  超时/不可达 → #22/#21 同 escape。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import queue
from app.jobs.types import JobType
from app.jobs.worker import register

EXPAND_SNIPPET_LIMIT = 4000  # 规则 2：doc.content 片段总量 ≤4000 字
EST_DEFAULT = 3
EST_MAX = 10
_ISO = "%Y-%m-%dT%H:%M:%SZ"


class ExpandDocItem(BaseModel):
    title: str
    content: str = ""


class ExpandLpItem(BaseModel):
    lp_title: str
    est_minutes: Optional[int] = None


class ExpandKpItem(BaseModel):
    kp_title: str
    summary: str = ""
    lp_list: list[ExpandLpItem] = Field(default_factory=list)


class ExpandOut(BaseModel):
    """任务规则 2 指定 schema（字段名逐字对齐，禁止漂移）。"""

    docs: list[ExpandDocItem] = Field(default_factory=list)
    kp_list: list[ExpandKpItem]


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _clamp_est(est: Optional[int]) -> int:
    """est ∈[3,10]：None/<3 → 3（R1 默认节奏）；>10 → 10（DB CHECK 收紧）。"""
    if est is None or est < EST_DEFAULT:
        return EST_DEFAULT
    return min(est, EST_MAX)


async def enqueue_expand(kb_id: int) -> tuple[int, bool]:
    """防重入队：同 kb 已有 pending/running expand → (原 job_id, True)；否则 (新, False)。

    事务内先查后写（decompose enqueue_within_tx 同型）；禁止嵌套使用。
    """
    async with db.tx():
        rows = await db.q(
            "SELECT id, payload FROM job_task "
            "WHERE type = :t AND status IN ('pending', 'running') AND user_id = :user_id",
            {"t": JobType.EXPAND_DOC.value},
        )
        for r in rows:
            try:
                p = json.loads(r["payload"]) if r["payload"] else {}
            except json.JSONDecodeError:
                continue
            if p.get("kb_id") == kb_id:
                return r["id"], True
        job_id = await queue.enqueue(JobType.EXPAND_DOC.value, {"kb_id": kb_id})
        return job_id, False


async def _snippet_and_docs(kb_id: int) -> str:
    """库内 ready 文档内容拼接，整体截 4000 字（规则 2 输入面）。"""
    rows = await db.q(
        "SELECT content FROM knowledge_doc "
        "WHERE kb_id = :kb AND user_id = :user_id AND status = 'ready' "
        "AND deleted_at IS NULL AND content IS NOT NULL "
        "ORDER BY id",
        {"kb": kb_id},
    )
    text = "\n\n".join(str(r["content"]) for r in rows if r["content"]).strip()
    if not text:
        raise AppError(ErrorCode.EXPAND_NO_POINT, details={"reason": "库内无可扩写内容"})
    return text[:EXPAND_SNIPPET_LIMIT]


async def _persist(kb_id: int, out: ExpandOut) -> None:
    """规则 3+4：单事务——先幂等清上轮 ai_generated 半截，再落 doc/kp/lp；空 KP 抛 #17 回滚。"""
    if not out.kp_list:
        raise AppError(ErrorCode.EXPAND_NO_POINT, details={"reason": "AI 返回 0 个知识点"})
    now = _utc_now()
    async with db.tx():
        # 规则 5 幂等：清洗本库 ai_generated 旧产物（软删；KP/LP 不在此清理范围，任务字面）
        await db.execute(
            "UPDATE knowledge_doc SET deleted_at = :now "
            "WHERE kb_id = :kb AND type = 'ai_generated' AND deleted_at IS NULL AND user_id = :user_id",
            {"kb": kb_id, "now": now},
        )
        first = out.docs[0] if out.docs else None
        doc = await db.q_one(
            "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
            "VALUES (:user_id, :kb, 'ai_generated', :t, :c, 'ready', :now) RETURNING id",
            {
                "kb": kb_id,
                "t": first.title if first else "AI 扩写文档",
                "c": first.content if first else "",
                "now": now,
            },
        )
        for ki, kp in enumerate(out.kp_list, start=1):
            kp_row = await db.q_one(
                "INSERT INTO knowledge_point (user_id, kb_id, doc_id, title, summary, order_index, created_at) "
                "VALUES (:user_id, :kb, :doc, :title, :summary, :oi, :now) RETURNING id",
                {
                    "kb": kb_id,
                    "doc": doc["id"],
                    "title": kp.kp_title,
                    "summary": kp.summary,
                    "oi": ki,
                    "now": now,
                },
            )
            for li, lp in enumerate(kp.lp_list, start=1):
                await db.execute(
                    "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
                    "VALUES (:user_id, :kp, :title, :est, '未学', :oi, :now)",
                    {
                        "kp": kp_row["id"],
                        "title": lp.lp_title,
                        "est": _clamp_est(lp.est_minutes),
                        "oi": li,
                        "now": now,
                    },
                )


async def handle(job_id: int, payload: dict[str, Any] | None) -> None:
    payload = payload or {}
    kb_id = int(payload.get("kb_id", 0))
    if not kb_id:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"kb_id": kb_id})
    kb = await db.q_one(
        "SELECT id, name FROM knowledge_base WHERE id = :kid AND user_id = :user_id AND deleted_at IS NULL",
        {"kid": kb_id},
    )
    if kb is None:
        raise AppError(ErrorCode.KB_NOT_FOUND, details={"kb_id": kb_id})

    snippet = await _snippet_and_docs(kb_id)
    ctx = {"kb_name": kb["name"], "materials": snippet}
    resp = await call_llm(Purpose.EXPAND, [{"role": "user", "content": json.dumps(ctx, ensure_ascii=False)}], schema=ExpandOut)
    parsed = resp.parsed
    if not isinstance(parsed, ExpandOut):  # transport 未走 schema 的兜底（真解析）
        from app.ai_core.schemas import extract_json

        parsed = ExpandOut.model_validate(extract_json(resp.text))
    await _persist(kb_id, parsed)


register(JobType.EXPAND_DOC.value, handle)

__all__ = [
    "ExpandOut",
    "enqueue_expand",
    "handle",
    "EXPAND_SNIPPET_LIMIT",
]
