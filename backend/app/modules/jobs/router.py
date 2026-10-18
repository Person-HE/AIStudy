"""GET /jobs/{job_id} 任务状态查询（T-008 规则 5；interaction-spec §5）。

唯一实现方（第 2 轮 B1 修正：T-032/042 仅是轮询消费方，非实现方）。
响应体：{job_id, type, status, progress:0..1, error_code?}；不存在→404 JOB_NOT_FOUND(#42)。
progress：pending=0，running 取 payload.progress，done/failed=1。
"""
from __future__ import annotations

import json

from fastapi import APIRouter

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

router = APIRouter(tags=["jobs"])  # /api/v1 前缀由 api_router 统一提供（避免双前缀）


@router.get("/jobs/{job_id}")
async def get_job(job_id: int) -> dict:
    row = await db.q_one(
        "SELECT id, type, status, payload, last_error FROM job_task "
        "WHERE id=:jid AND user_id=:user_id",
        {"jid": job_id},
    )
    if row is None:
        raise AppError(ErrorCode.JOB_NOT_FOUND)
    status = row["status"]
    if status == "pending":
        progress: float = 0.0
    elif status == "running":
        payload = json.loads(row["payload"]) if row["payload"] else {}
        progress = float(payload.get("progress") or 0.0)
    else:  # done / failed
        progress = 1.0
    return {
        "job_id": row["id"],
        "type": row["type"],
        "status": status,
        "progress": progress,
        "error_code": row["last_error"] if status == "failed" else None,
    }
