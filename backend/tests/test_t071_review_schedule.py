"""T-071 复习任务生成单测（07-review-domain.md）。

映射表（任务→用例落点）：
- 验收 2 基线常量与 flows §8 序列逐值一致（比对测试：字面量表×3——秒/标签/字典）。
- 验收 1 幂等：同 mastered 重复触发只 1 条 pending 任务（含经 hooks 链路）。
- 首档 5min（due_at=now+300s、baseline_interval='5m'、ai_adjust=1.0、pending）。
- 验收 3 kept 推进至 30d 封顶循环（不再增长；链路含 dispatch 回置需复习）。
- 验收 4 decayed → lp 仍需复习（矩阵自环，不迁移）+ 新任务档位回退前一档。
- ai_adjust<1/2 → due_at 提前/推迟（rule 2 倍乘口径）。
- kept 边非法迁移（lp 非「需复习」）→ #29 且不建下档（调用方 tx 内可回滚）。
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.config import constants as C
from app.core import db, hooks
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.status_machine import update_lp_status
from app.jobs.tasks import review_schedule as rs
from tests.conftest import make_lp

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _parse(s: str) -> datetime:
    return datetime.strptime(s, _ISO).replace(tzinfo=timezone.utc)


async def _tasks(lp_id: int | None = None) -> list[dict]:
    sql = (
        "SELECT id, lp_id, due_at, baseline_interval, ai_adjust, status, result, "
        "created_at, completed_at, deleted_at FROM review_task WHERE user_id = :user_id"
    )
    params: dict = {}
    if lp_id is not None:
        sql += " AND lp_id = :lp"
        params["lp"] = lp_id
    return await db.q(sql, params)


# --------------------------------------------------------------------------- #
# 比对测试：基线常量 ↔ flows §8 字面量序列（验收 2）
# --------------------------------------------------------------------------- #


async def test_baseline_constants_match_flows_8():
    assert C.FORGET_BASELINE_SECONDS == (
        300, 1_800, 43_200, 86_400, 172_800, 345_600, 604_800, 1_296_000, 2_592_000,
    )
    assert C.FORGET_BASELINE_LABELS == ("5m", "30m", "12h", "1d", "2d", "4d", "7d", "15d", "30d")
    assert C.FORGET_CAP_SECONDS == 2_592_000
    # 标签逐位 1:1 对齐为字典映射（review_schedule 消费口径）
    assert rs._INTERVAL_SECONDS == {
        "5m": 300,
        "30m": 1_800,
        "12h": 43_200,
        "1d": 86_400,
        "2d": 172_800,
        "4d": 345_600,
        "7d": 604_800,
        "15d": 1_296_000,
        "30d": 2_592_000,
    }


async def test_hook_registration_wired():
    from app.core.hooks import _CHECK_MASTERED_HOOKS

    assert rs.schedule_first_review in _CHECK_MASTERED_HOOKS


# --------------------------------------------------------------------------- #
# 首档 5min + 验收 1 幂等
# --------------------------------------------------------------------------- #


async def test_first_task_five_minutes_pending(db_conn):
    lp = await make_lp("已掌握")
    await rs.schedule_first_review({"lp_id": lp})
    rows = await _tasks(lp)
    assert len(rows) == 1
    r = rows[0]
    assert r["baseline_interval"] == "5m"
    assert r["ai_adjust"] == 1.0
    assert r["status"] == "pending"
    assert r["result"] is None
    assert r["completed_at"] is None
    assert r["deleted_at"] is None
    # due_at = now +5min（±3s 布设误差容差）
    assert abs((_parse(r["due_at"]) - datetime.now(timezone.utc)).total_seconds() - 300) < 3


async def test_idempotent_duplicate_mastered_one_pending(db_conn):
    lp = await make_lp("已掌握")
    await rs.schedule_first_review({"lp_id": lp})
    await rs.schedule_first_review({"lp_id": lp})
    rows = await _tasks(lp)
    assert len(rows) == 1
    # 经 hooks 链路触发同样幂等（判过事务外重复 emit 的守卫口径）
    await hooks.emit_check_mastered({"lp_id": lp, "lp_title": "x", "check_id": 1})
    rows = await _tasks(lp)
    assert len(rows) == 1


# --------------------------------------------------------------------------- #
# 验收 3：kept 推进至 30d 封顶循环
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("start,kept_next", [("7d", "15d"), ("15d", "30d"), ("30d", "30d")])
async def test_kept_advances_and_caps_at_30d(db_conn, start, kept_next):
    lp = await make_lp("需复习")
    nxt = await rs.on_review_complete({"lp_id": lp, "baseline_interval": start}, "kept", 1.0)
    assert nxt["baseline_interval"] == kept_next
    new_task = await db.q_one(
        "SELECT status, result, due_at FROM review_task WHERE user_id = :user_id AND id = :id",
        {"id": nxt["review_task_id"]},
    )
    assert new_task["status"] == "pending" and new_task["result"] is None
    # kept 边：需复习→已掌握（flows §2）
    status = await db.scalar(
        "SELECT status FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert status == "已掌握"


async def test_kept_cap_cycle_no_growth_on_30d(db_conn):
    """验收 3：30d 后 kept 仍 30d，不再增长；lp 需先经 dispatch 回置需复习。"""
    lp = await make_lp("需复习")
    first = await rs.on_review_complete({"lp_id": lp, "baseline_interval": "30d"}, "kept", 1.0)
    assert first["baseline_interval"] == "30d"
    await update_lp_status(lp, "需复习")  # dispatch 段③ 已掌握→需复习（模拟 T-072 扫描）
    second = await rs.on_review_complete(
        {"lp_id": lp, "baseline_interval": first["baseline_interval"]}, "kept", 1.0
    )
    assert second["baseline_interval"] == "30d"
    rows = await _tasks(lp)
    assert len(rows) == 2 and all(r["status"] == "pending" for r in rows)


# --------------------------------------------------------------------------- #
# 验收 4：decayed → lp 仍需复习 + 档位回退前一档
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("start,prev", [("4d", "2d"), ("2d", "1d"), ("1d", "12h"), ("30m", "5m"), ("5m", "5m")])
async def test_decayed_steps_back_to_previous_tier(db_conn, start, prev):
    lp = await make_lp("需复习")
    nxt = await rs.on_review_complete({"lp_id": lp, "baseline_interval": start}, "decayed", 1.0)
    assert nxt["baseline_interval"] == prev
    status = await db.scalar(
        "SELECT status FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert status == "需复习"  # 矩阵自环：不迁移、不下调（mastery 写归 T-073）
    task = await db.q_one(
        "SELECT status, result FROM review_task WHERE user_id = :user_id AND id = :id",
        {"id": nxt["review_task_id"]},
    )
    assert task["status"] == "pending" and task["result"] is None


async def test_due_at_scaled_by_ai_adjust(db_conn):
    """rule 2：due_at=now+档位秒×ai_adjust（AI>1 推迟，AI<1 提前）。"""
    lp = await make_lp("需复习")
    nxt = await rs.on_review_complete({"lp_id": lp, "baseline_interval": "5m"}, "decayed", 0.5)
    assert nxt["baseline_interval"] == "5m"  # decayed 保 5m 下限
    due = await db.scalar(
        "SELECT due_at FROM review_task WHERE user_id = :user_id AND id = :id",
        {"id": nxt["review_task_id"]},
    )
    assert abs((_parse(due) - datetime.now(timezone.utc)).total_seconds() - 150) < 3
    # kept ×2.0：5m → 30m 档 → 1800×2=3600s
    await update_lp_status(lp, "需复习")
    nxt2 = await rs.on_review_complete({"lp_id": lp, "baseline_interval": "5m"}, "kept", 2.0)
    assert nxt2["baseline_interval"] == "30m"


async def test_kept_on_non_review_lp_rejected_29_no_task(db_conn):
    """kept 边仅限 需复习→已掌握：lp 学习中 → #29，且不建下档任务。"""
    lp = await make_lp("学习中")
    with pytest.raises(AppError) as ei:
        await rs.on_review_complete({"lp_id": lp, "baseline_interval": "5m"}, "kept", 1.0)
    assert ei.value.code == ErrorCode.INVALID_STATE_TRANSITION
    rows = await _tasks(lp)
    assert rows == []
