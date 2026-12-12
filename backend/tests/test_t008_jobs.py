"""T-008 jobs worker 骨架 —— 验收测试。

覆盖 01-scaffold.md T-008 验收：
- enqueue→worker 执行假任务→done
- 3 次退避（1/5/15min）→failed 且 last_error 保留（>3 次失败判定 failed）
- 两 claim 并发不重复领取同一 job
- GET /jobs/{job_id} 返回契约五字段；不存在 id→404 JOB_NOT_FOUND(#42)
- 进度映射：pending=0、running 取 payload.progress、done/failed=1
"""
from __future__ import annotations

import asyncio

import pytest

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import queue
from app.jobs.worker import TASKS, _run_one, register, run_worker
from app.modules.jobs.router import get_job


async def test_enqueue_and_claim_sets_running(db_conn):
    jid = await queue.enqueue("dummy")
    claimed = await queue.claim(2)
    assert len(claimed) == 1 and claimed[0]["id"] == jid and claimed[0]["type"] == "dummy"
    row = await db.q_one("SELECT status, runs FROM job_task WHERE id=:jid AND user_id=:user_id", {"jid": jid})
    assert row["status"] == "running" and row["runs"] == 1
    assert await queue.claim(2) == []  # 无更多可领


async def test_worker_runs_enqueued_job_to_done(db_conn):
    flag: dict = {}

    async def handler(job_id, payload):
        flag["ran"] = True

    register("w1", handler)
    jid = await queue.enqueue("w1")
    stop = asyncio.Event()
    task = asyncio.create_task(run_worker(stop_event=stop, tick=0.02))
    done = False
    for _ in range(200):
        row = await db.q_one("SELECT status FROM job_task WHERE id=:jid AND user_id=:user_id", {"jid": jid})
        if row and row["status"] == "done":
            done = True
            break
        await asyncio.sleep(0.02)
    stop.set()
    await asyncio.wait_for(task, timeout=5)
    assert done, "worker 未将任务置为 done"
    assert flag.get("ran") is True


async def test_three_backoffs_then_failed_with_last_error(db_conn):
    async def boom(job_id, payload):
        raise RuntimeError("kaboom")

    register("fail", boom)
    jid = await queue.enqueue("fail")
    for _ in range(4):  # 4 次尝试：runs 1→2→3(退避)→4(>3 判 failed)
        claimed = await queue.claim(1)
        if not claimed:
            await db.execute(
                "UPDATE job_task SET next_run_at=created_at WHERE id=:jid AND user_id=:user_id",
                {"jid": jid},
            )
            claimed = await queue.claim(1)
        assert claimed, "无任务可领"
        await _run_one(claimed[0])
    row = await db.q_one(
        "SELECT status, last_error FROM job_task WHERE id=:jid AND user_id=:user_id", {"jid": jid}
    )
    assert row["status"] == "failed"
    assert row["last_error"] == "kaboom"


async def test_concurrent_claim_no_overlap(db_conn):
    for _ in range(4):
        await queue.enqueue("c")
    a, b = await asyncio.gather(queue.claim(2), queue.claim(2))
    ids_a = {j["id"] for j in a}
    ids_b = {j["id"] for j in b}
    assert ids_a and ids_b
    assert ids_a.isdisjoint(ids_b)
    assert ids_a | ids_b == {1, 2, 3, 4}


async def test_get_job_five_fields_and_404(db_conn):
    jid = await queue.enqueue("g", {"progress": 0.5})
    await queue.claim(1)  # → running
    resp = await get_job(jid)
    assert set(resp.keys()) == {"job_id", "type", "status", "progress", "error_code"}
    assert resp["job_id"] == jid
    assert resp["type"] == "g"
    assert resp["status"] == "running"
    assert resp["progress"] == 0.5
    with pytest.raises(AppError) as exc:
        await get_job(999999)
    assert exc.value.code is ErrorCode.JOB_NOT_FOUND


async def test_get_job_progress_pending_and_done(db_conn):
    async def noop(job_id, payload):
        pass

    register("p", noop)
    jid = await queue.enqueue("p")
    assert (await get_job(jid))["progress"] == 0.0  # pending
    await queue.claim(1)
    await _run_one({"id": jid, "type": "p", "payload": None})
    out = await get_job(jid)
    assert out["status"] == "done" and out["progress"] == 1.0


def test_jobtype_enum_complete():
    from app.jobs.types import JobType

    assert {t.value for t in JobType} == {
        "parse_doc", "expand_doc", "gen_video", "gen_animation", "gen_text",
        "decompose", "review_dispatch", "notice_dispatch", "backup",
        "purge_soft_deleted", "health_print", "export",  # health_print=T-106 自续摘要
        "agent_cycle",  # S2 智能体影子循环（只记提案不执行）
    }


async def test_apperror_failure_stores_code_name(db_conn):
    """域末 L2 审计修正复验：AppError 失败存错误码名（GET /jobs.error_code 与 decompose 推导口径）。"""

    async def boom(job_id, payload):
        raise AppError(ErrorCode.DECOMPOSE_NOT_ATOMIC)

    register("apperr", boom)
    jid = await queue.enqueue("apperr")
    claimed = await queue.claim(1)
    await _run_one(claimed[0])
    row = await db.q_one(
        "SELECT last_error FROM job_task WHERE id=:jid AND user_id=:user_id", {"jid": jid}
    )
    assert row["last_error"] == "DECOMPOSE_NOT_ATOMIC"
