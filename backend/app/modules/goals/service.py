"""goals 服务（T-024；契约 §3、flows §3、T-023 规则 3 推导）。

映射表（02-ding-domain.md T-024 业务规则→实现位置）：
- 规则 1 POST /goals → create_goal()：#1 由 schema 校验、diagnostic_id 无效→#8、
  active 配额 50→#45、同步建专属 KB（name="目标：{前30字}#{goal_id}"——用户裁定 2026-10-19，
  化解 kb UNIQUE(user_id,name) 与"同名目标允许"验收条的冲突）、enqueue_decompose、
  201 {goal_id,job_id,kb_id}；diagnostic_id=0 按缺省处理（用户裁定）。
- 规则 2 GET /goals → list_goals()：status 过滤（all 含三态）+ decompose 推导。
- 规则 3 GET /goals/{goal_id} → get_goal()：#9；ready 附 path（最新一条，refine 重拆后取新树）
  与 plans。
- 规则 4 POST /goals/{id}/refine → refine()：该 goal 专属 KB 下任何 LP status≠未学→409 #29
  （REFINE_LOCKED 复用此码，B13#3）；否则 enqueue_decompose 全树重拆（防重复用由 T-023 保证）→202 {job_id}。
- 规则 5 无 DELETE 端点（契约 §3 未列，不实现）。
- 规则 6 错误汇总：#9/#45/#29/#8/#1（#1 走 pydantic→全局 422 handler）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

from app.config.constants import GOAL_ACTIVE_QUOTA
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs.tasks.decompose import enqueue_decompose, enqueue_within_tx
from app.jobs.types import JobType

_ISO = "%Y-%m-%dT%H:%M:%SZ"

# job_task.status → 契约 decompose.status（T-023 规则 3 口径）
_JOB_TO_DECOMPOSE = {"pending": "pending", "running": "running", "done": "ready", "failed": "failed"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def _goal_or_404(goal_id: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT id, description, status, kb_id, diagnostic_id FROM goal "
        "WHERE id = :gid AND user_id = :user_id AND deleted_at IS NULL",
        {"gid": goal_id},
    )
    if row is None:
        raise AppError(ErrorCode.GOAL_NOT_FOUND, details={"goal_id": goal_id})
    return row


async def _latest_decompose_jobs() -> dict[int, dict[str, Any]]:
    """type=decompose 的最新 job 按 goal_id 归组（payload.goal_id 匹配，T-023 规则 3）。"""
    rows = await db.q(
        "SELECT id, status, last_error, payload FROM job_task "
        "WHERE user_id = :user_id AND type = :t AND deleted_at IS NULL ORDER BY id",
        {"t": JobType.DECOMPOSE.value},
    )
    latest: dict[int, dict[str, Any]] = {}
    for r in rows:
        try:
            payload = json.loads(r["payload"]) if r["payload"] else {}
            gid = int(payload.get("goal_id", -1))
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
        if gid >= 0:
            latest[gid] = r
    return latest


def _decompose_of(job: Optional[dict[str, Any]]) -> dict[str, Any]:
    if job is None:
        # 兜底：goal 仅经 POST /goals 创建即必有 job；无 job 视作 pending（登记口径）
        return {"status": "pending"}
    out: dict[str, Any] = {"status": _JOB_TO_DECOMPOSE.get(job["status"], "pending")}
    if out["status"] == "failed":
        out["error_code"] = job["last_error"]  # 契约 error_code?：仅 failed 携带（jobs router 同口径）
    return out


async def create_goal(
    description: str, source_text: str, diagnostic_id: Optional[int]
) -> dict[str, Any]:
    if diagnostic_id:  # 0/null 均按缺省（用户裁定 2026-10-19）；正数查无此行→#8
        d = await db.q_one(
            "SELECT id FROM diagnostic_result WHERE id = :did AND user_id = :user_id AND deleted_at IS NULL",
            {"did": diagnostic_id},
        )
        if d is None:
            raise AppError(ErrorCode.DIAGNOSTIC_NOT_FOUND, details={"diagnostic_id": diagnostic_id})
    async with db.tx():
        active = await db.scalar(
            "SELECT COUNT(*) FROM goal WHERE user_id = :user_id AND status = 'active' AND deleted_at IS NULL",
            {},
        )
        if active >= GOAL_ACTIVE_QUOTA:
            raise AppError(ErrorCode.GOAL_LIMIT, details={"quota": GOAL_ACTIVE_QUOTA})
        now = _utc_now()
        g = await db.q_one(
            "INSERT INTO goal (user_id, description, source_text, diagnostic_id, created_at) "
            "VALUES (:user_id, :d, :s, :diag, :now) RETURNING id",
            {"d": description, "s": source_text, "diag": diagnostic_id or None, "now": now},
        )
        kb = await db.q_one(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, :n, :now) RETURNING id",
            {"n": f"目标：{description[:30]}#{g['id']}", "now": now},  # 用户裁定：追加 #goal_id 防唯一索引撞名
        )
        await db.execute(
            "UPDATE goal SET kb_id = :kb WHERE id = :gid AND user_id = :user_id",
            {"kb": kb["id"], "gid": g["id"]},
        )
        job_id = await enqueue_within_tx(g["id"])  # 同事务内入队（db.tx 禁嵌套，走 T-023 防重内核）
    return {"goal_id": g["id"], "job_id": job_id, "kb_id": kb["id"]}


async def list_goals(status: str) -> list[dict[str, Any]]:
    if status == "all":
        rows = await db.q(
            "SELECT id, description, status, kb_id FROM goal "
            "WHERE user_id = :user_id AND deleted_at IS NULL ORDER BY id",
            {},
        )
    else:
        rows = await db.q(
            "SELECT id, description, status, kb_id FROM goal "
            "WHERE user_id = :user_id AND deleted_at IS NULL AND status = :st ORDER BY id",
            {"st": status},
        )
    latest = await _latest_decompose_jobs()
    return [
        {
            "goal_id": r["id"],
            "description": r["description"],
            "status": r["status"],
            "kb_id": r["kb_id"],
            "decompose": _decompose_of(latest.get(r["id"])),
        }
        for r in rows
    ]


async def get_goal(goal_id: int) -> dict[str, Any]:
    g = await _goal_or_404(goal_id)
    latest = await _latest_decompose_jobs()
    dec = _decompose_of(latest.get(g["id"]))
    out: dict[str, Any] = {
        "goal_id": g["id"],
        "description": g["description"],
        "status": g["status"],
        "kb_id": g["kb_id"],
        "decompose": dec,
    }
    if dec["status"] == "ready":
        path = await db.q_one(
            "SELECT id, kp_order FROM learning_path WHERE goal_id = :gid AND user_id = :user_id "
            "AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
            {"gid": goal_id},
        )
        if path is not None:
            out["path"] = {"path_id": path["id"], "kp_order": json.loads(path["kp_order"])}
            plans = await db.q(
                "SELECT id, week_start FROM plan WHERE path_id = :pid AND user_id = :user_id "
                "AND deleted_at IS NULL ORDER BY week_start",
                {"pid": path["id"]},
            )
            out["plans"] = [{"plan_id": p["id"], "week_start": p["week_start"]} for p in plans]
    return out


async def refine(goal_id: int) -> dict[str, int]:
    g = await _goal_or_404(goal_id)
    bad = await db.q_one(
        "SELECT lp.id AS lp_id FROM learning_point lp "
        "JOIN knowledge_point kp ON kp.id = lp.kp_id AND kp.user_id = :user_id "
        "JOIN goal g ON g.id = :gid AND g.kb_id = kp.kb_id AND g.user_id = :user_id "
        "WHERE lp.user_id = :user_id AND lp.deleted_at IS NULL AND lp.status <> '未学' LIMIT 1",
        {"gid": goal_id},
    )
    if bad is not None:
        raise AppError(
            ErrorCode.INVALID_STATE_TRANSITION, details={"learning_point_id": bad["lp_id"]}
        )
    job_id = await enqueue_decompose(goal_id)
    return {"job_id": job_id}


__all__ = ["create_goal", "list_goals", "get_goal", "refine"]
