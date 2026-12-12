"""S4 单测：确认档执行链 + 周信号确认提案 + B 轨读取切换 + 复检池出池。

覆盖：
- cycle 周信号规则（S4-A）：本周 checks_done=0 且掌握点>0 → action:recheck_confirm
  （autonomy=confirm，executed=0）；快照态规则优先；无信号零提案。
- confirm 执行链（service.confirm_proposal）：404 #2 / 幂等 / 409 #29 非确认档 /
  400 #39 未确认 / 确认执行（通知落库 + executed=1）。
- B 轨读取切换（S4-B）：policy.read_policy_int 回落默认；登记值生效（可解析/不可解析）。
- monitoring hint 冷却消费切换：policy_rule 登记值生效（evaluate_focus 行为面）。
- 出池（S4-C）：mastered → active 池项软删 + 台账；无池项静默；出池后可再入池。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.core.errors import AppError
from app.modules.agent import cycle as agent_cycle
from app.modules.agent import policy as agent_policy
from app.modules.agent import service as agent_service
from app.modules.agent import tools as agent_tools
from app.modules.monitoring import service as monitoring_service

_CST = ZoneInfo("Asia/Shanghai")
_ISO = "%Y-%m-%dT%H:%M:%SZ"
_NOW = datetime.now(timezone.utc)


def _ts_ago(minutes: float) -> str:
    return (_NOW - timedelta(minutes=minutes)).strftime(_ISO)


def _cst_week_label() -> str:
    iso = datetime.now(tz=_CST).date().isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


async def _insert_snapshot(state: str, minutes_ago: float = 1.0) -> None:
    await db.admin_execute(
        "INSERT INTO state_snapshot (user_id, session_state, prev_state, focus, fatigue, "
        "engagement, frustration, created_at) VALUES (1, ?, 'normal', 0.5, 0.5, 0.5, 0.5, ?)",
        (state, _ts_ago(minutes_ago)),
    )


async def _insert_week_record(pm: int, cd: int, rate: float = 0.0) -> None:
    await db.admin_execute(
        "INSERT INTO learning_record (user_id, period_type, period_value, points_mastered, "
        "checks_done, check_pass_rate, created_at) VALUES (1, 'week', ?, ?, ?, ?, ?)",
        (_cst_week_label(), pm, cd, rate, _ts_ago(1)),
    )


async def _log_rows() -> list[dict[str, Any]]:
    return await db.admin_q("SELECT * FROM adaptation_log WHERE user_id = 1 ORDER BY id")


# --------------------------------------------------------------------------- #
# S4-A：周信号确认档提案
# --------------------------------------------------------------------------- #


async def test_cycle_week_recheck_confirm_proposal(db_conn):
    await _insert_snapshot("normal")
    await _insert_week_record(pm=3, cd=0)
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is True and out["key_name"] == "action:recheck_confirm"
    assert out["autonomy"] == "confirm" and out["executed"] is False  # 确认档不直调
    row = (await _log_rows())[0]
    assert row["autonomy_level"] == "confirm" and row["executed"] == 0


async def test_cycle_week_signal_requires_zero_checks(db_conn):
    """本周已有检验（checks_done>0）→ 不提案。"""
    await _insert_snapshot("normal")
    await _insert_week_record(pm=3, cd=2, rate=0.5)
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is False and out["reason"] == "no_rule_hit"


async def test_cycle_snapshot_state_rules_win_over_week_signal(db_conn):
    """优先级：快照态规则 > 周信号（fatigued → notify_break 而非复诊）。"""
    await _insert_snapshot("fatigued")
    await _insert_week_record(pm=2, cd=0)
    out = await agent_cycle.run_cycle()
    assert out["key_name"] == "action:suggest_break"


async def test_cycle_week_recheck_dedup_guard(db_conn):
    await _insert_snapshot("normal")
    await _insert_week_record(pm=1, cd=0)
    await agent_cycle.run_cycle()
    out2 = await agent_cycle.run_cycle()
    assert out2["proposed"] is False and out2["reason"] == "deduped"
    assert len(await _log_rows()) == 1


# --------------------------------------------------------------------------- #
# S4-A：confirm 执行链
# --------------------------------------------------------------------------- #


async def _make_confirm_proposal() -> int:
    await _insert_snapshot("normal")
    await _insert_week_record(pm=2, cd=0)
    out = await agent_cycle.run_cycle()
    rows = await _log_rows()
    assert out["proposed"] is True
    return int(rows[-1]["id"])


async def test_confirm_missing_404(db_conn):
    with pytest.raises(AppError) as ei:
        await agent_service.confirm_proposal(999, True)
    assert ei.value.code.name == "RESOURCE_NOT_FOUND"


async def test_confirm_requires_explicit_ok_400(db_conn):
    pid = await _make_confirm_proposal()
    with pytest.raises(AppError) as ei:
        await agent_service.confirm_proposal(pid, False)
    assert ei.value.code.name == "CONFIRM_REQUIRED"


async def test_confirm_rejects_auto_proposal_409(db_conn):
    """executed=0 的非确认档行（历史影子/S2 遗留面）→ 409 无确认语义。"""
    await db.admin_execute(
        "INSERT INTO adaptation_log (user_id, autonomy_level, key_name, new_value, "
        "reason, trigger_state, executed, created_at) VALUES "
        "(1, 'auto', 'action:suggest_break', NULL, '历史影子提案', 'fatigued', 0, ?)",
        (_ts_ago(1),),
    )
    pid = int((await _log_rows())[-1]["id"])
    with pytest.raises(AppError) as ei:
        await agent_service.confirm_proposal(pid, True)
    assert ei.value.code.name == "INVALID_STATE_TRANSITION"


async def test_confirm_idempotent_for_executed_auto_proposal(db_conn):
    """已执行的自动档提案确认 → 幂等返回（不重复执行）。"""
    await _insert_snapshot("fatigued")
    await agent_cycle.run_cycle()  # 自动档立即执行 executed=1
    pid = int((await _log_rows())[-1]["id"])
    out = await agent_service.confirm_proposal(pid, True)
    assert out == {"id": pid, "executed": True, "idempotent": True}
    rows = await db.admin_q("SELECT id FROM notification WHERE user_id = 1")
    assert len(rows) == 1  # 不重复发通知


async def test_confirm_executes_recheck_notification(db_conn):
    pid = await _make_confirm_proposal()
    out = await agent_service.confirm_proposal(pid, True)
    assert out == {"id": pid, "executed": True, "idempotent": False}
    rows = await db.admin_q(
        "SELECT channel, title, status FROM notification WHERE user_id = 1"
    )
    assert len(rows) == 1 and rows[0]["channel"] == "inapp"
    assert (await _log_rows())[-1]["executed"] == 1  # 台账闭环（一.19）


async def test_confirm_idempotent_on_second_call(db_conn):
    pid = await _make_confirm_proposal()
    await agent_service.confirm_proposal(pid, True)
    out2 = await agent_service.confirm_proposal(pid, True)
    assert out2 == {"id": pid, "executed": True, "idempotent": True}
    rows = await db.admin_q("SELECT id FROM notification WHERE user_id = 1")
    assert len(rows) == 1  # 不重复执行


# --------------------------------------------------------------------------- #
# S4-B：B 轨读取切换
# --------------------------------------------------------------------------- #


async def test_read_policy_int_falls_back_to_default(db_conn):
    assert await agent_policy.read_policy_int("HINT_COOLDOWN_MS", 600000) == 600000


async def test_read_policy_int_uses_registered_value(db_conn):
    await db.admin_execute(
        "INSERT INTO policy_rule (user_id, key, value, track, created_at) "
        "VALUES (1, 'HINT_COOLDOWN_MS', '120000', 'B', ?)",
        (_ts_ago(1),),
    )
    assert await agent_policy.read_policy_int("HINT_COOLDOWN_MS", 600000) == 120000


async def test_read_policy_int_unparseable_falls_back(db_conn):
    await db.admin_execute(
        "INSERT INTO policy_rule (user_id, key, value, track, created_at) "
        "VALUES (1, 'HINT_COOLDOWN_MS', 'abc', 'B', ?)",
        (_ts_ago(1),),
    )
    assert await agent_policy.read_policy_int("HINT_COOLDOWN_MS", 600000) == 600000


async def test_monitoring_hint_cooldown_consumes_policy_value(db_conn):
    """消费面切换（行为面）：登记 2min 冷却 → hint 后立即重发剩余 ≈2min（非默认 10min）。"""
    monitoring_service.reset_focus_state()
    await db.admin_execute(
        "INSERT INTO policy_rule (user_id, key, value, track, created_at) "
        "VALUES (1, 'HINT_COOLDOWN_MS', '120000', 'B', ?)",
        (_ts_ago(1),),
    )
    first = await monitoring_service.evaluate_focus(
        type("B", (), {"trigger": "idle", "duration_ms": 240000, "page_path": "/learn/1"})()
    )
    assert first["action"] == "hint"  # 冷却未启动 → 首发提示
    second = await monitoring_service.evaluate_focus(
        type("B", (), {"trigger": "idle", "duration_ms": 240000, "page_path": "/learn/1"})()
    )
    assert second["action"] == "none" and second["reason"] == "hint_cooldown"
    remaining = second["cooldown_remaining_ms"]
    assert 110000 < remaining <= 120000  # 登记值生效（默认 600000 会 >590000）


# --------------------------------------------------------------------------- #
# S4-C：复检池出池
# --------------------------------------------------------------------------- #


async def test_drain_pool_on_mastered(db_conn):
    await agent_tools.on_check_complete({"check_id": 1, "lp_id": 7, "result": "not_mastered"})
    await agent_tools.on_check_complete({"check_id": 2, "lp_id": 7, "result": "mastered"})
    pool = await db.admin_q("SELECT kind, deleted_at FROM item_pool WHERE user_id = 1")
    assert len(pool) == 1 and pool[0]["deleted_at"] is not None  # 软删出池
    logs = await _log_rows()
    assert [r["key_name"] for r in logs] == ["tool:seed_recheck_pool", "tool:drain_recheck_pool"]
    assert logs[1]["executed"] == 1


async def test_drain_pool_silent_when_not_seeded(db_conn):
    """无池项 → 静默返回（零动作零台账）。"""
    await agent_tools.on_check_complete({"check_id": 1, "lp_id": 7, "result": "mastered"})
    assert await db.admin_q("SELECT id FROM item_pool WHERE user_id = 1") == []
    assert await _log_rows() == []


async def test_reseed_after_drain(db_conn):
    """出池后再检不过 → 可再入池（幂等面按 active 行判定）。"""
    await agent_tools.on_check_complete({"check_id": 1, "lp_id": 7, "result": "not_mastered"})
    await agent_tools.on_check_complete({"check_id": 2, "lp_id": 7, "result": "mastered"})
    await agent_tools.on_check_complete({"check_id": 3, "lp_id": 7, "result": "not_mastered"})
    active = await db.admin_q(
        "SELECT id FROM item_pool WHERE user_id = 1 AND deleted_at IS NULL"
    )
    assert len(active) == 1


# --------------------------------------------------------------------------- #
# S5-B：monitoring 分级三键 B 轨化（IDLE_MS/STRONG_MS/STRONG_COOLDOWN_MS）+ status 一致性
# --------------------------------------------------------------------------- #


async def test_monitoring_idle_threshold_consumes_policy_value(db_conn):
    """IDLE_MS 登记 10min：4min 失焦 < 阈值 → below_threshold（默认 3min 会进 hint）。"""
    monitoring_service.reset_focus_state()
    await db.admin_execute(
        "INSERT INTO policy_rule (user_id, key, value, track, created_at) "
        "VALUES (1, 'IDLE_MS', '600000', 'B', ?)",
        (_ts_ago(1),),
    )
    out = await monitoring_service.evaluate_focus(
        type("B", (), {"trigger": "idle", "duration_ms": 240000, "page_path": "/learn/1"})()
    )
    assert out["action"] == "none" and out["reason"] == "below_threshold"


async def _insert_strong_log(minutes_ago: float) -> None:
    await db.admin_execute(
        "INSERT INTO intervention_log (user_id, trigger, threshold_applied, action, created_at) "
        "VALUES (1, 'idle', 300000, 'popup', ?)",
        (_ts_ago(minutes_ago),),
    )


async def test_monitoring_strong_cooldown_consumes_policy_value(db_conn):
    """STRONG_COOLDOWN_MS 登记 1min：5min 前强介入 → 冷却已过（默认 30min 仍在冷却）。"""
    monitoring_service.reset_focus_state()
    await _insert_strong_log(5.0)
    await db.admin_execute(
        "INSERT INTO policy_rule (user_id, key, value, track, created_at) "
        "VALUES (1, 'STRONG_COOLDOWN_MS', '60000', 'B', ?)",
        (_ts_ago(1),),
    )
    out = await monitoring_service.evaluate_focus(
        type("B", (), {"trigger": "idle", "duration_ms": 360000, "page_path": "/learn/1"})()
    )
    # 冷却过 → 进入 AI 决策面（测试 transport 不可达 → 降级 popup），非 strong_cooldown
    assert out["reason"] != "strong_cooldown"
    assert out["action"] == "popup"  # R1-B8 降级面


async def test_monitoring_strong_cooldown_default_still_guards(db_conn):
    """无登记行 → constants 默认 30min：5min 前强介入 → 仍在冷却。"""
    monitoring_service.reset_focus_state()
    await _insert_strong_log(5.0)
    out = await monitoring_service.evaluate_focus(
        type("B", (), {"trigger": "idle", "duration_ms": 360000, "page_path": "/learn/1"})()
    )
    assert out["action"] == "none" and out["reason"] == "strong_cooldown"
    assert out["cooldown_remaining_ms"] > 20 * 60 * 1000


async def test_monitoring_status_consistent_with_policy(db_conn):
    """S5-B 下发一致性：status 端点逐值与 policy_rule 登记同源（消费/下发一致面）。"""
    from app.modules.monitoring.router import status as status_endpoint

    await db.admin_execute(
        "INSERT INTO policy_rule (user_id, key, value, track, created_at) "
        "VALUES (1, 'IDLE_MS', '600000', 'B', ?), (1, 'HINT_COOLDOWN_MS', '120000', 'B', ?)",
        (_ts_ago(1), _ts_ago(1)),
    )
    body = await status_endpoint()
    assert body["thresholds"]["idle_ms"] == 600000
    assert body["hint_cooldown_ms"] == 120000
    assert body["adjustable"] is False  # 无设置 UI（B 轨调节仅经 agent 循环）


async def test_monitoring_status_falls_back_to_constants(db_conn):
    """无登记行 → status 下发 constants 默认（行为零变化面）。"""
    from app.config import constants as C
    from app.modules.monitoring.router import status as status_endpoint

    body = await status_endpoint()
    assert body["thresholds"]["idle_ms"] == C.IDLE_MS
    assert body["hint_cooldown_ms"] == C.HINT_COOLDOWN_MS


# --------------------------------------------------------------------------- #
# 端点形状（TestClient）
# --------------------------------------------------------------------------- #


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "s4.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_confirm_endpoint_contract(client):
    r = client.post("/api/v1/agent/proposals/999/confirm", json={"confirm_ok": True})
    assert r.status_code == 404
    assert r.json()["code"] == "RESOURCE_NOT_FOUND"
    # confirm_ok 缺省 false → 400 #39（对存在提案才触发；404 先行=契约顺序面）
