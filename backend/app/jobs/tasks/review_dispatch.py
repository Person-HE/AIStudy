"""jobs/tasks/review_dispatch（T-072）：到期复习任务扫描与回流（ops §3 定时类）。

- 每 5 分钟一个周期（rule 1 自续）：执行完再排自己 enqueue_scheduled_next
  （REVIEW_DISPATCH，next_run_at=now+5min）；启动引导 ensure_schedule()
  先查无 pending/running 的 review_dispatch 才补一期（重启不重复、断点续跑）。
- 任务体（rule 2）：SELECT review_task WHERE status='pending' AND due_at<=now
  → 逐条同事务：update_lp_status(lp,'需复习')（flows §2 已掌握→需复习唯一隐式
  边；lp 已需复习为矩阵自环不重复迁移=幂等）+ hooks.emit_review_due(lp)
  （T-091 接站内通知；占位=无订阅）。B16：不 bump review_count、不自造状态——
  本任务只产生事件（rule 3，频率控制归 notice_dispatch 侧 T-092）。
- rule 4 连续失败 3 次 job failed 告警：worker _mark_failed runs>3 置 failed
  终态（last_error=码名/文本），T-106 队列自警消费 GET /jobs 列表。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config import constants as C
from app.core import db, hooks
from app.core.status_machine import update_lp_status
from app.jobs import queue
from app.jobs.types import JobType

_ISO = "%Y-%m-%dT%H:%M:%SZ"

_SCAN_SQL = (
    "SELECT t.id AS task_id, t.lp_id, lp.title FROM review_task t "
    "JOIN learning_point lp ON lp.id = t.lp_id AND lp.deleted_at IS NULL "
    "WHERE t.user_id = :user_id AND t.status = 'pending' AND t.due_at <= :now "
    "AND t.deleted_at IS NULL"
)

_PENDING_SELF_SQL = (
    "SELECT id FROM job_task WHERE user_id = :user_id AND type = :jt "
    "AND status IN ('pending','running')"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def ensure_schedule() -> int:
    """启动引导（lifespan）：无 in-flight dispatch 才补一期；返回分发期 job_id。"""
    en_route = await db.q_one(_PENDING_SELF_SQL, {"jt": JobType.REVIEW_DISPATCH.value})
    if en_route is not None:
        return int(en_route["id"])
    return await queue.enqueue_scheduled_next(
        JobType.REVIEW_DISPATCH.value, C.REVIEW_DISPATCH_INTERVAL_MIN
    )


async def handle_review_dispatch(job_id: int, payload: Any) -> None:
    """到期任务扫描：lp 回流需复习 + emit_review_due 事件；执行完自续下一期。"""
    rows = await db.q(_SCAN_SQL, {"now": _utc_now()})
    for r in rows:
        lp_id = int(r["lp_id"])
        # 逐条同事务（rule 2）：迁移 + 到期事件同一 tx；任一失败该期 job 整体重试/自愈。
        async with db.tx():
            await update_lp_status(lp_id, "需复习")
            await hooks.emit_review_due(
                {"lp_id": lp_id, "title": str(r["title"] or ""), "review_task_id": int(r["task_id"])}
            )
    await queue.enqueue_scheduled_next(
        JobType.REVIEW_DISPATCH.value, C.REVIEW_DISPATCH_INTERVAL_MIN
    )


# 模块导入期注册（main.py 导入即 register 约定，同 decompose/parse_doc）。
from app.jobs import worker  # noqa: E402

worker.register(JobType.REVIEW_DISPATCH.value, handle_review_dispatch)
