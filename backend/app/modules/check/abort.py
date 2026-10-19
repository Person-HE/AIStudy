"""check abort（T-055 中止与恢复；AC-010-2、flows §2、domain-model §4、B19）。

映射表（05-checking-domain.md T-055 业务规则→实现位置）：
- 规则 1：POST /checks/{check_id}/abort——status=running→aborted（记 finished_at 语义
  时间戳）；同事务 lp 检中→待检（状态机边 ⑤，B5 补边；flows §2 唯一边——检仅从待检
  开启，无 from_status 列/多来源场景，B4）；不判定不落 result/judge_signals。
- 规则 2：互斥检查只看 running（T-051 _running_session 同口径）——aborted 后同 lp 可重开。
- 规则 3：aborted 会话保留原样供审计（无扫尾 job——B19：不注册 cleanup_aborted_stale，
  ops §3 无此任务类型；行不删不占互斥）；离开页面前 confirm 属前端 T-056。
- 规则 4：检不存在→404 CHECK_NOT_FOUND #26；已 finished/aborted 再 abort→409
  CHECK_NOT_RUNNING #50（表内码 B13#15）。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.status_machine import update_lp_status

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def abort_check(check_id: int) -> dict[str, Any]:
    """规则 1/4：中止收口（同事务：session→aborted + lp 检中→待检，边 ⑤）。"""
    row = await db.q_one(
        "SELECT id, lp_id, status FROM check_session "
        "WHERE id = :cid AND user_id = :user_id AND deleted_at IS NULL",
        {"cid": check_id},
    )
    if row is None:
        raise AppError(ErrorCode.CHECK_NOT_FOUND, details={"check_id": check_id})  # #26
    if row["status"] != "running":
        # finished/aborted 再 abort → #50（判定/中止均不可重放）
        raise AppError(ErrorCode.CHECK_NOT_RUNNING, details={"check_id": check_id})

    async with db.tx():
        cur = await db.execute(
            "UPDATE check_session SET status = 'aborted', finished_at = :now "
            "WHERE id = :cid AND user_id = :user_id AND status = 'running'",
            {"now": _utc_now(), "cid": check_id},
        )
        if cur.rowcount != 1:  # 并发窗口（恰被 complete/abort 收口）→ #50（tx 已回滚）
            raise AppError(ErrorCode.CHECK_NOT_RUNNING, details={"check_id": check_id})
        await update_lp_status(row["lp_id"], "待检")  # 同事务边 ⑤（AC-010-2）
    return {"check_id": check_id, "status": "aborted"}
