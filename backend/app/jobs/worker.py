"""后台 worker（T-008 规则 2/3/4）。

- TASKS：任务类型 → 处理函数 注册表；各域在启动前 register（T-008 仅空壳，任务体分散各域实现）。
- run_worker：进程内循环（并发 2，1s tick），claim 后并发执行；停机信号下优雅等待在飞任务 ≤30s。
- 失败退避（ops §3）：runs 1→+1min、2→+5min、3→+15min、>3→status=failed 并保留 last_error。
- 边界：不实现具体任务体（constitution：业务在各自模块）。
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from app.core import db
from app.core.errors import AppError
from app.core.notify import NOTIFY_JOB_DONE_TYPES, NOTIFY_JOB_FAIL_TYPES, notify_job_outcome
from app.jobs import queue

# 任务类型 → 处理函数（签名为 async def handler(job_id: int, payload: Any | None)）
TASKS: dict[str, Callable[[int, Any], Awaitable[None]]] = {}

# 失败退避曲线（分钟）：runs 递增对应第几次重试
_BACKOFF_MIN = {1: 1, 2: 5, 3: 15}

_inflight: set[asyncio.Task] = set()
_ISO = "%Y-%m-%dT%H:%M:%SZ"


def register(job_type: str, handler: Callable[[int, Any], Awaitable[None]]) -> None:
    """注册一个任务处理函数（各域启动时调用）。"""
    TASKS[job_type] = handler


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def _mark_done(job_id: int) -> None:
    await db.execute(
        "UPDATE job_task SET status='done', next_run_at=:now WHERE id=:jid AND user_id=:user_id",
        {"now": _utc_now(), "jid": job_id},
    )


async def _mark_failed(job_id: int, exc: Exception) -> bool:
    """落失败延迟或终态；返回 True=已置终态 failed（T-091 rule 4b 在此接线通知）。"""
    row = await db.q_one(
        "SELECT runs FROM job_task WHERE id=:jid AND user_id=:user_id", {"jid": job_id}
    )
    runs = row["runs"] if row else 1
    # AppError 存错误码名（契约 GET /jobs.error_code 与 T-023 decompose 推导按码名消费）；
    # 其余异常存文本截断（域末 L2 审计修正：此前一律存 str 致 error_code 语义错位）。
    if isinstance(exc, AppError):
        err = exc.code.name
    else:
        err = str(exc)[:2000]
    if runs > 3:
        await db.execute(
            "UPDATE job_task SET status='failed', last_error=:err WHERE id=:jid AND user_id=:user_id",
            {"err": err, "jid": job_id},
        )
        return True
    delay = _BACKOFF_MIN.get(runs, 15)
    next_at = (datetime.now(timezone.utc) + timedelta(minutes=delay)).strftime(_ISO)
    await db.execute(
        "UPDATE job_task SET status='pending', next_run_at=:nt, last_error=:err "
        "WHERE id=:jid AND user_id=:user_id",
        {"nt": next_at, "err": err, "jid": job_id},
    )
    return False


async def _run_one(job: dict) -> None:
    job_id = job["id"]
    jtype = job["type"]
    raw = job.get("payload")
    payload = json.loads(raw) if raw else None
    handler = TASKS.get(jtype)
    try:
        if handler is None:
            raise RuntimeError(f"未注册任务类型: {jtype}")
        await handler(job_id, payload)
    except Exception as exc:  # noqa: BLE001 — 任务失败需落库并重试/标记 failed
        terminal = await _mark_failed(job_id, exc)
        if terminal and jtype in NOTIFY_JOB_FAIL_TYPES:
            await notify_job_outcome(jtype, payload, failed=True)  # T-091 rule 4b
    else:
        await _mark_done(job_id)
        if jtype in NOTIFY_JOB_DONE_TYPES:
            await notify_job_outcome(jtype, payload, failed=False)  # T-091 rule 4b


async def run_worker(
    *,
    stop_event: asyncio.Event | None = None,
    concurrency: int = 2,
    tick: float = 1.0,
    max_shutdown_wait: float = 30.0,
) -> None:
    """worker 主循环：每 tick 领取 (并发-在飞) 个任务并发执行；stop 后优雅等待在飞任务 ≤30s。"""
    while stop_event is None or not stop_event.is_set():
        free = concurrency - len(_inflight)
        if free > 0:
            for job in await queue.claim(free):
                task = asyncio.create_task(_run_one(job))
                _inflight.add(task)
                task.add_done_callback(_inflight.discard)
        try:
            if stop_event is None:
                await asyncio.sleep(tick)
            else:
                await asyncio.wait_for(stop_event.wait(), timeout=tick)
        except asyncio.TimeoutError:
            pass
    if _inflight:
        await asyncio.wait(_inflight, timeout=max_shutdown_wait)


__all__ = ["TASKS", "register", "run_worker"]
