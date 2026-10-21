"""jobs/tasks/purge_soft_deleted（T-103；ops §3）：软删 30 天过期物理清理，自续每日一期。

- 启动引导 ensure_schedule（lifespan）无 in-flight 才补一期（next=now 立即 purge 一次）；
  handle 执行 purge → enqueue 自续 next_run_at=now+24h。
- 物理删除顺序按 domain FK 树先子后父（lesson_media/intervention_log/checklist_item/
  checklist_item_lp→lp→kp→doc→check_session/review_task/learning_record/achievement/
  diagnostic_result/goal→path→plan→checklist→kb→…）；FK 破坏（父行未删时子行悬空）
  → 捕 IntegrityError 跳过保留至下轮（容错不报错）。
- cutoff=now-SOFT_DELETE_WINDOW_DAYS；`deleted_at < :cut`（等号=刚好 30 天整 → 已过期）；
  purge 前不提示（恢复窗口已过；最终一致性由 FK 容错兜底）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.config.constants import SOFT_DELETE_WINDOW_DAYS
from app.core import db
from app.jobs import queue
from app.jobs.types import JobType

_BACKUP_MIN = 24 * 60  # 自续间隔（分钟）
_ISO_D = "%Y-%m-%dT%H:%M:%SZ"
_PURGE_TYPE = JobType.PURGE_SOFT_DELETED.value

# 依 ops §3 数据树顺序 lp→kp→doc→kb→path→plan→checklist→goal→…（先子后父；FK 破坏=容错保留下轮）
_PURGE_ORDER: tuple[str, ...] = (
    "learning_point",
    "knowledge_point",
    "knowledge_doc",
    "check_session",
    "review_task",
    "learning_record",
    "achievement",
    "diagnostic_result",
    "knowledge_base",
    "learning_path",
    "plan",
    "checklist_item",
    "goal",
    "lesson_media",
    "intervention_log",
    "ai_conversation",
    "ai_call_log",
    "notification",
    "user_setting",
    "push_subscription",
    "job_task",
)

_PENDING_SELF_SQL = (
    "SELECT id FROM job_task WHERE user_id = :user_id AND type = :jt "
    "AND status IN ('pending','running')"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO_D)


async def purge_expired(now: datetime | None = None) -> dict[str, int]:
    """物理删除全部 past-cutoff 软删行；返回 {表: 删除行数}。"""
    stamp = now if now is not None else datetime.now(timezone.utc)
    cutoff = (stamp - timedelta(days=SOFT_DELETE_WINDOW_DAYS)).strftime(_ISO_D)
    counts: dict[str, int] = {}
    for table in _PURGE_ORDER:
        try:
            cursor = await db.execute(
                f"DELETE FROM {table} WHERE user_id = :user_id AND deleted_at < :cut",
                {"cut": cutoff},
            )
        except Exception:  # noqa: BLE001 —— FK 破坏=父行未删时子行保留至下轮（容错不报错）
            continue
        n = int(cursor.rowcount or 0)
        if n:
            counts[table] = n
    return counts


async def handle_purge_tick(job_id: int, payload: object) -> None:
    """purge 一期：执行 → 自续 next=now+24h（payload 携带本期 ran_at 摘要）。"""
    counts = await purge_expired()
    await db.execute(
        "UPDATE job_task SET payload = :p WHERE id = :jid AND user_id = :user_id",
        {"p": json.dumps({"ran_at": _utc_now(), "purged": counts}, ensure_ascii=False),
         "jid": job_id},
    )
    next_at = (datetime.now(timezone.utc) + timedelta(minutes=_BACKUP_MIN)).strftime(_ISO_D)
    await queue.enqueue(_PURGE_TYPE, {"ran_at": _utc_now()}, next_run_at=next_at)


async def ensure_schedule() -> int:
    """启动引导：无 in-flight 才补一期（立即 purge 一次，next 自续 +24h）。"""
    en_route = await db.q_one(_PENDING_SELF_SQL, {"jt": _PURGE_TYPE})
    if en_route is not None:
        return int(en_route["id"])
    return await queue.enqueue(_PURGE_TYPE, None)  # next_run_at=now → 立即执行


# 模块导入期注册（main.py 导入即 register 约定）。
from app.jobs import worker  # noqa: E402

worker.register(_PURGE_TYPE, handle_purge_tick)
