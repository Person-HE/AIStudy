"""S6 单测：replan_week 确认档提案（选项 C）+ plans 周完成率读口 + confirm 文案分流。

- get_week_progress：当周聚合（CST 周一界）；空周 total=0。
- cycle replan 规则：周四起、项 ≥5、完成率 <30% → action:replan_confirm
  （confirm/executed=0）；周三不提案；完成率高不提案；项少不提案。
- confirm 文案分流：replan 提案确认 → 引导通知（零计划写入面）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.core import db
from app.modules.agent import cycle as agent_cycle
from app.modules.agent import service as agent_service
from app.modules.plans import service as plans_service

_CST = ZoneInfo("Asia/Shanghai")
_ISO = "%Y-%m-%dT%H:%M:%SZ"
_NOW = datetime.now(timezone.utc)


def _ts_ago(minutes: float) -> str:
    return (_NOW - timedelta(minutes=minutes)).strftime(_ISO)


def _week_start_iso() -> str:
    today = datetime.now(tz=_CST).date()
    return (today - timedelta(days=today.weekday())).isoformat()


async def _make_plan_id() -> int:
    """goal→path→plan 全链（FK ON）；week_start=本周一（id 经 SELECT 取，同 make_lp 先例）。"""
    await db.admin_execute(
        "INSERT INTO goal (user_id, description, source_text, status, created_at) "
        "VALUES (1, 'S6 测试目标', '', 'active', ?)",
        (_ts_ago(1),),
    )
    gid = await db.scalar(
        "SELECT id FROM goal WHERE user_id = :user_id ORDER BY id DESC LIMIT 1", {}
    )
    await db.admin_execute(
        "INSERT INTO learning_path (user_id, goal_id, kp_order, created_at) VALUES (1, ?, '[]', ?)",
        (gid, _ts_ago(1)),
    )
    path_id = await db.scalar(
        "SELECT id FROM learning_path WHERE user_id = :user_id ORDER BY id DESC LIMIT 1", {}
    )
    await db.admin_execute(
        "INSERT INTO plan (user_id, path_id, week_start, created_at) VALUES (1, ?, ?, ?)",
        (path_id, _week_start_iso(), _ts_ago(1)),
    )
    return int(
        await db.scalar(
            "SELECT id FROM plan WHERE user_id = :user_id ORDER BY id DESC LIMIT 1", {}
        )
    )


async def _insert_week_items(done: int, not_done: int) -> None:
    """当周 checklist 项（date 分布在当周窗口内）。"""
    plan_id = await _make_plan_id()
    today = datetime.now(tz=_CST).date()
    monday = today - timedelta(days=today.weekday())
    for i in range(done + not_done):
        await db.admin_execute(
            "INSERT INTO checklist_item (user_id, plan_id, date, done, created_at) "
            "VALUES (1, ?, ?, ?, ?)",
            (plan_id, (monday + timedelta(days=i % 6)).isoformat(), 1 if i < done else 0, _ts_ago(1)),
        )


async def _insert_snapshot(state: str) -> None:
    await db.admin_execute(
        "INSERT INTO state_snapshot (user_id, session_state, prev_state, focus, fatigue, "
        "engagement, frustration, created_at) VALUES (1, ?, 'normal', 0.5, 0.5, 0.5, 0.5, ?)",
        (state, _ts_ago(1)),
    )


async def _log_rows() -> list[dict[str, Any]]:
    return await db.admin_q("SELECT * FROM adaptation_log WHERE user_id = 1 ORDER BY id")


async def test_week_progress_aggregation(db_conn):
    await _insert_week_items(done=2, not_done=3)
    prog = await plans_service.get_week_progress()
    assert prog["total"] == 5 and prog["done"] == 2


async def test_week_progress_empty_week(db_conn):
    prog = await plans_service.get_week_progress()
    assert prog["total"] == 0 and prog["done"] == 0


@pytest.mark.skipif(
    datetime.now(tz=_CST).weekday() >= 3, reason="replan 信号需周四前运行"
)
async def test_replan_not_before_thursday(db_conn):
    await _insert_snapshot("normal")
    await _insert_week_items(done=1, not_done=4)
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is False


@pytest.mark.skipif(
    datetime.now(tz=_CST).weekday() < 3, reason="replan 信号需周四及以后运行"
)
async def test_replan_confirm_proposal(db_conn):
    await _insert_snapshot("normal")
    await _insert_week_items(done=1, not_done=4)
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is True and out["key_name"] == "action:replan_confirm"
    assert out["autonomy"] == "confirm" and out["executed"] is False
    row = (await _log_rows())[0]
    assert row["autonomy_level"] == "confirm" and "不自动改动计划" in row["reason"]


@pytest.mark.skipif(
    datetime.now(tz=_CST).weekday() < 3, reason="对照面需周四及以后运行"
)
async def test_replan_not_when_rate_ok(db_conn):
    await _insert_snapshot("normal")
    await _insert_week_items(done=3, not_done=2)  # 3/5=60%
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is False


@pytest.mark.skipif(
    datetime.now(tz=_CST).weekday() < 3, reason="对照面需周四及以后运行"
)
async def test_replan_not_when_too_few_items(db_conn):
    await _insert_snapshot("normal")
    await _insert_week_items(done=0, not_done=3)
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is False


async def test_confirm_replan_guides_manual_replan(db_conn):
    """replan 提案确认 → 引导通知（选项 C：手动重排引导，零计划写入）。"""
    today_wd = datetime.now(tz=_CST).weekday()
    if today_wd < 3:  # 周四前直接造行（不依赖信号窗）
        await db.admin_execute(
            "INSERT INTO adaptation_log (user_id, autonomy_level, key_name, new_value, "
            "reason, trigger_state, executed, created_at) VALUES "
            "(1, 'confirm', 'action:replan_confirm', NULL, '确认档提案：重排', 'normal', 0, ?)",
            (_ts_ago(1),),
        )
        pid = int((await _log_rows())[-1]["id"])
    else:
        await _insert_snapshot("normal")
        await _insert_week_items(done=1, not_done=4)
        await agent_cycle.run_cycle()
        pid = int((await _log_rows())[-1]["id"])
    out = await agent_service.confirm_proposal(pid, True)
    assert out == {"id": pid, "executed": True, "idempotent": False}
    rows = await db.admin_q("SELECT title FROM notification WHERE user_id = 1")
    assert rows[0]["title"] == "计划可以松一松"
    # 零计划写入面：checklist 聚合不变（done 位未被触碰）
    prog = await plans_service.get_week_progress()
    assert prog["total"] == 5 and prog["done"] == 1
