"""T-072 到期派发 job 单测（07-review-domain.md）。

映射表（任务→用例落点）：
- 验收 1：到期任务扫描 lp 转需复习；重复扫描不重复迁移（矩阵自环，lp 已需复习无#29）。
- 验收 2：自续——每期执行完有下一次 run 记录（enqueue_scheduled_next +5min）。
- 验收 3：mock 钩子收到 on_review_due(lp) 调用（lp_id/title/review_task_id）。
- 验收 4：未到期任务不被扫到（lp 状态不动、事件不触发）。
- ensure_schedule：无 in-flight 补一期 + 幂等（已有 pending/running 不重复）。
- 软删 lp / done 任务 / 软删任务不扫。
- queue.enqueue_scheduled_next 便捷函数形状（type 恒本轮 JobType，next_run_at≈+5min）。
- 迁移边矩阵：非「已掌握→需复习」场景（lp 已被用户重学=学习中）→ #29 整期失败，先扫的部分行仍各自已提交。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core import db, hooks
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import queue
from app.jobs.types import JobType
from app.jobs.tasks import review_dispatch as rd
from tests.conftest import NOW, make_lp

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _mini(sec: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=sec)).strftime(_ISO)


async def _mk_task(lp_id: int, *, due: str, interval: str = "5m") -> int:
    tid = await db.scalar(
        "INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, "
        "status, result, created_at, completed_at, deleted_at) "
        "VALUES (:user_id, :lp, :due, :iv, 1.0, 'pending', NULL, :now, NULL, NULL) RETURNING id",
        {"lp": lp_id, "due": due, "iv": interval, "now": NOW},
    )
    return int(tid)


class _DueSpy:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def __call__(self, payload: dict) -> None:
        self.calls.append(payload)


@pytest.fixture()
def due_spy():
    spy = _DueSpy()
    hooks._REVIEW_DUE_HOOKS.append(spy)
    yield spy
    hooks._REVIEW_DUE_HOOKS.remove(spy)


async def test_due_task_flips_lp_to_review_and_emits(db_conn, due_spy):
    lp = await make_lp("已掌握")
    tid = await _mk_task(lp, due=_mini(-10))
    await rd.handle_review_dispatch(0, None)
    status = await db.scalar(
        "SELECT status FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert status == "需复习"
    assert due_spy.calls == [
        {"lp_id": lp, "title": "lp-t", "review_task_id": tid}
    ]


async def test_rescan_idempotent_no_duplicate_transition(db_conn, due_spy):
    """验收 1：lp 已需复习再扫不重复迁移（自环不报 #29；迁移只此一次形态幂等）。"""
    lp = await make_lp("已掌握")
    await _mk_task(lp, due=_mini(-10))
    await rd.handle_review_dispatch(0, None)
    # 第二次完整扫描（下一期）：lp 改变后的已修版再扫描事件仍按设计继续触发，
    await rd.handle_review_dispatch(0, None)
    status = await db.scalar(
        "SELECT status FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert status == "需复习"  # 迁移幂等：重复扫描仍需复习，未报错不重复 flips
    assert len(due_spy.calls) == 2  # 本任务只产生事件（rule 3），频率控制归 T-092


async def test_future_due_not_scanned(db_conn, due_spy):
    """验收 4：未到期不可扫描。"""
    lp = await make_lp("已掌握")
    await _mk_task(lp, due=_mini(600))
    await rd.handle_review_dispatch(0, None)
    status = await db.scalar(
        "SELECT status FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert status == "已掌握"
    assert due_spy.calls == []


async def test_done_and_soft_deleted_not_scanned(db_conn, due_spy):
    lp = await make_lp("已掌握")
    # done 任务不扫（result/done 恒终态）
    await _mk_task(lp, due=_mini(-10))
    await db.execute(
        "UPDATE review_task SET status='done', result='kept', completed_at=:now "
        "WHERE status='pending' AND user_id = :user_id",
        {"now": NOW},
    )
    # 同 lp 复用：软删任务不扫
    tid_soft = await _mk_task(lp, due=_mini(-10))
    await db.execute(
        "UPDATE review_task SET deleted_at=:now WHERE id = :tid AND user_id = :user_id",
        {"now": NOW, "tid": tid_soft},
    )
    await rd.handle_review_dispatch(0, None)
    status = await db.scalar(
        "SELECT status FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert status == "已掌握"
    assert due_spy.calls == []


async def test_soft_deleted_lp_task_not_scanned(db_conn, due_spy):
    """软删 lp 的到期 pending 任务也不扫（JOIN lp.deleted_at 过滤）。"""
    lp = await make_lp("已掌握")
    await _mk_task(lp, due=_mini(-10))
    await db.execute(
        "UPDATE learning_point SET deleted_at=:now WHERE id = :lp AND user_id = :user_id",
        {"now": NOW, "lp": lp},
    )
    await rd.handle_review_dispatch(0, None)
    status = await db.scalar(
        "SELECT id FROM learning_point WHERE user_id = :user_id AND id = :lp AND deleted_at IS NULL",
        {"lp": lp},
    )
    assert status is None and due_spy.calls == []


async def test_self_schedule_next_period(db_conn):
    """验收 2：自续——每期执行完有下一次 run 记录（pending dequeue）。"""
    lp = await make_lp("已掌握")
    await _mk_task(lp, due=_mini(-10))
    await rd.handle_review_dispatch(0, None)
    row = await db.q_one(
        "SELECT type, status, next_run_at FROM job_task WHERE user_id = :user_id "
        "AND type = :jt AND status = 'pending' ORDER BY id DESC LIMIT 1",
        {"jt": JobType.REVIEW_DISPATCH.value},
    )
    assert row is not None and row["type"] == "review_dispatch"
    nr = datetime.strptime(row["next_run_at"], _ISO).replace(tzinfo=timezone.utc)
    assert abs((nr - datetime.now(timezone.utc)).total_seconds() - 300) < 3


async def test_ensure_schedule_seeds_once(db_conn):
    first = await rd.ensure_schedule()
    assert first > 0
    again = await rd.ensure_schedule()
    assert again == first  # 已有 in-flight → 复用同一期（重启不重复）
    row = await db.q_one(
        "SELECT status, next_run_at FROM job_task WHERE user_id = :user_id AND id = :id", {"id": first}
    )
    assert row["status"] == "pending"
    nr = datetime.strptime(row["next_run_at"], _ISO).replace(tzinfo=timezone.utc)
    assert abs((nr - datetime.now(timezone.utc)).total_seconds() - 300) < 3
    # 已到期的 in-flight 期也可 claim（worker 领取路径形状）
    claimed = await queue.claim(1)
    assert claimed == []  # +5min 未到期不会被领走


async def test_enqueue_scheduled_next_shape(db_conn):
    jid = await queue.enqueue_scheduled_next(JobType.REVIEW_DISPATCH.value, 5)
    row = await db.q_one(
        "SELECT type, status, runs, next_run_at FROM job_task WHERE user_id = :user_id AND id = :id", {"id": jid}
    )
    assert row["type"] == "review_dispatch" and row["status"] == "pending" and row["runs"] == 0
    nr = datetime.strptime(row["next_run_at"], _ISO).replace(tzinfo=timezone.utc)
    assert abs((nr - datetime.now(timezone.utc)).total_seconds() - 300) < 3


async def test_registration_wired(db_conn):
    from app.jobs.worker import TASKS

    assert TASKS.get(JobType.REVIEW_DISPATCH.value) is rd.handle_review_dispatch


async def test_non_matrix_edge_fails_period(db_conn, due_spy):
    """迁移边矩阵权威：lp 被用户重学（学习中）→ #29 整期失败（先扫得多行仍已提交）。"""
    lp = await make_lp("学习中")
    await _mk_task(lp, due=_mini(-10))
    with pytest.raises(AppError) as ei:
        await rd.handle_review_dispatch(0, None)
    assert ei.value.code == ErrorCode.INVALID_STATE_TRANSITION
    status = await db.scalar(
        "SELECT status FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert status == "学习中"  # 未到期不迁移；矩阵不出现 学习中→需复习
