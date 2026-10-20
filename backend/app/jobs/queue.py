"""任务队列（T-008 规则 1）：enqueue + 原子 claim。

job_task 表（domain-model §2）为进程内 worker 的唯一任务源；无 Redis/Celery（单用户，禁止过度设计）。
claim 用单条 `UPDATE ... RETURNING` 原子领取（同进程并发不重复领取，见单测）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from app.core import db

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _after_minutes(minutes: int) -> str:
    from datetime import timedelta

    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime(_ISO)


async def enqueue_scheduled_next(job_type: str, minutes: int, payload: object = None) -> int:
    """调度类任务自续便捷（T-072 rule 1）：执行完再排自己 next_run_at=now+minutes。"""
    return await enqueue(job_type, payload, next_run_at=_after_minutes(minutes))


async def enqueue(job_type: str, payload: object = None, *, next_run_at: str | None = None) -> int:
    """入队一个任务，返回 job_id。payload 可为 dict（序列化为 JSON）或 None。"""
    payload_json = json.dumps(payload, ensure_ascii=False) if payload is not None else None
    cur = await db.execute(
        """INSERT INTO job_task (user_id, type, payload, status, runs, next_run_at, last_error, created_at)
           VALUES (:user_id, :type, :payload, 'pending', 0, :nt, NULL, :now)""",
        {"type": job_type, "payload": payload_json, "nt": next_run_at or _utc_now(), "now": _utc_now()},
    )
    return cur.lastrowid


async def claim(limit: int = 2) -> list[dict]:
    """原子领取至多 limit 个到期 pending 任务，置为 running 并 runs+=1。

    单条 UPDATE...RETURNING 保证并发隔离（两 claim 不重复领取同一 job）。
    """
    now = _utc_now()
    cur = await db.execute(
        """UPDATE job_task
           SET status='running', runs = runs + 1
           WHERE id IN (
             SELECT id FROM job_task
             WHERE status='pending' AND next_run_at <= :now AND user_id=:user_id
             LIMIT :lim
           )
           RETURNING id, type, payload, runs""",
        {"now": now, "lim": limit},
    )
    return [dict(r) for r in await cur.fetchall()]


async def reset_runs(job_id: int, payload: object = None) -> int:
    """人工重试复位（T-043 rule 3）：job 三败终态 failed 后，人工重试复用同一 job 行——
    status=pending、runs=0、next_run_at=now、last_error=NULL，payload 可刷新（默认原样）。

    行不存在 → ValueError（调用方回落 enqueue 新 job）；返回该 job_id（复用同 id）。
    """
    now = _utc_now()
    sets = "status='pending', runs=0, next_run_at=:now, last_error=NULL"
    params: dict[str, object] = {"now": now, "jid": job_id}
    if payload is not None:
        sets += ", payload=:p"
        params["p"] = json.dumps(payload, ensure_ascii=False)
    cur = await db.execute(
        f"UPDATE job_task SET {sets} WHERE id = :jid AND user_id = :user_id", params  # noqa: S608
    )
    if cur.rowcount != 1:
        raise ValueError(f"job 不存在或非本位用户: {job_id}")
    return job_id


__all__ = ["enqueue", "claim", "reset_runs", "enqueue_scheduled_next"]
