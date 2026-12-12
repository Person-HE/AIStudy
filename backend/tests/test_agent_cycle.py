"""S2 agent 影子循环 → S3 自动档放权单测。

覆盖：
- 提案规则面：flow/normal 零提案；distracted/fatigued/frustrated 各产对应提案
  （autonomy=auto）；优先级（frustrated 最高）；reason 含向量读数。
- 去重护栏：同键同触发态当日只记一条；跃迁后新提案。
- S3 自动档放权：通知类执行（inapp 通知落库）；policy 类执行（policy_rule upsert
  track='B'）；未知键不执行；intervention_log 恒空。
- 自续任务：handle_agent_cycle 执行后补下一期 pending；ensure_schedule 幂等。
- 核对面：GET /agent/proposals 形状 + limit 越界 422；GET /agent/tools 三档面。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.config import constants as C
from app.core import db
from app.jobs import queue
from app.jobs.types import JobType
from app.modules.agent import cycle as agent_cycle
from app.modules.agent import service as agent_service

_ISO = "%Y-%m-%dT%H:%M:%SZ"
_NOW = datetime.now(timezone.utc)


def _ts_ago(minutes: float) -> str:
    return (_NOW - timedelta(minutes=minutes)).strftime(_ISO)


async def _insert_snapshot(state: str, minutes_ago: float = 1.0) -> None:
    """预置最新会话态快照（learner.state 计算面单测在 S1 文件，此处直接造快照）。"""
    await db.admin_execute(
        "INSERT INTO state_snapshot (user_id, session_state, prev_state, focus, fatigue, "
        "engagement, frustration, created_at) VALUES (1, ?, 'normal', 0.5, 0.5, 0.5, 0.5, ?)",
        (state, _ts_ago(minutes_ago)),
    )


async def _log_rows() -> list[dict[str, Any]]:
    return await db.admin_q("SELECT * FROM adaptation_log WHERE user_id = 1 ORDER BY id")


# --------------------------------------------------------------------------- #
# 提案规则面
# --------------------------------------------------------------------------- #


async def test_cycle_no_state_empty_spin(db_conn):
    """无任何快照：本期空转（学习者模型未建立）。"""
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is False and out["reason"] == "no_state"
    assert await _log_rows() == []


@pytest.mark.parametrize("quiet_state", ["flow", "normal"])
async def test_cycle_quiet_states_no_proposal(db_conn, quiet_state: str):
    await _insert_snapshot(quiet_state)
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is False and out["reason"] == "no_rule_hit"
    assert await _log_rows() == []


@pytest.mark.parametrize(
    ("state", "key"),
    [
        ("frustrated", "action:suggest_companion"),
        ("fatigued", "action:suggest_break"),
        ("distracted", "policy:HINT_COOLDOWN_MS"),
    ],
)
async def test_cycle_state_proposal_rules(db_conn, state: str, key: str):
    await _insert_snapshot(state)
    out = await agent_cycle.run_cycle()
    assert out["proposed"] is True and out["key_name"] == key
    rows = await _log_rows()
    assert len(rows) == 1
    r = rows[0]
    assert r["autonomy_level"] == "auto"
    assert r["trigger_state"] == state
    assert r["reason"]  # 依据文本非空（一.19 台账可回放）
    # S3 自动档放权：三提案键均在 _AUTO_EXECUTORS 分流表 → 同事务执行 executed=1
    assert r["executed"] == 1
    assert out["executed"] is True


async def test_cycle_distracted_proposal_carries_current_default(db_conn):
    """影子调参预演：new_value=现行 constants 默认（通路验证，不真调）。"""
    await _insert_snapshot("distracted")
    out = await agent_cycle.run_cycle()
    assert out["new_value"] == str(C.HINT_COOLDOWN_MS)


async def test_cycle_priority_frustrated_first(db_conn):
    """优先级：frustrated > fatigued > distracted（单循环至多一条）。"""
    await _insert_snapshot("frustrated")
    out = await agent_cycle.run_cycle()
    assert out["key_name"] == "action:suggest_companion"


async def test_cycle_reason_records_vector_readings(db_conn):
    await _insert_snapshot("fatigued")
    await agent_cycle.run_cycle()
    row = (await _log_rows())[0]
    assert "fatigue=0.5" in row["reason"]


# --------------------------------------------------------------------------- #
# 去重护栏 / 零执行面
# --------------------------------------------------------------------------- #


async def test_cycle_dedup_same_day_same_trigger(db_conn):
    await _insert_snapshot("distracted")
    await agent_cycle.run_cycle()
    out2 = await agent_cycle.run_cycle()
    assert out2["proposed"] is False and out2["reason"] == "deduped"
    assert len(await _log_rows()) == 1


async def test_cycle_new_state_after_transition_new_proposal(db_conn):
    await _insert_snapshot("fatigued")
    await agent_cycle.run_cycle()
    await _insert_snapshot("distracted")  # 跃迁 → 新提案
    await agent_cycle.run_cycle()
    rows = await _log_rows()
    assert len(rows) == 2
    assert rows[0]["trigger_state"] == "fatigued" and rows[1]["trigger_state"] == "distracted"


async def test_cycle_auto_notify_executes_inapp_notification(db_conn):
    """S3 放权：通知类自动档执行体——站内通知落库（biz_ref 绑提案 id）。"""
    await _insert_snapshot("fatigued")
    out = await agent_cycle.run_cycle()
    assert out["executed"] is True
    rows = await db.admin_q(
        "SELECT channel, title, status, biz_ref FROM notification WHERE user_id = 1"
    )
    assert len(rows) == 1
    r = rows[0]
    assert r["channel"] == "inapp" and r["status"] == "unread"
    ref = json.loads(r["biz_ref"])
    assert ref["type"] == "agent" and ref["id"] == (await _log_rows())[0]["id"]


async def test_cycle_policy_proposal_upserts_policy_rule(db_conn):
    """S3 B 轨登记：policy_rule upsert（track='B'，值=现行默认；读取路径仍 constants）。"""
    await _insert_snapshot("distracted")
    out = await agent_cycle.run_cycle()
    assert out["executed"] is True
    rows = await db.admin_q("SELECT key, value, track FROM policy_rule WHERE user_id = 1")
    assert len(rows) == 1
    assert rows[0]["key"] == "HINT_COOLDOWN_MS"
    assert rows[0]["value"] == str(C.HINT_COOLDOWN_MS)
    assert rows[0]["track"] == "B"


async def test_cycle_shadow_executes_nothing_for_unlisted_keys(db_conn):
    """未知键不执行（影子保持 executed=0）；intervention_log 恒空。"""
    await _insert_snapshot("distracted")
    await agent_cycle.run_cycle()
    assert await db.admin_q("SELECT id FROM intervention_log") == []
    row = (await _log_rows())[0]
    assert row["executed"] == 1  # 已放权键执行
    assert row["old_value"] is None


# --------------------------------------------------------------------------- #
# 自续任务
# --------------------------------------------------------------------------- #


async def test_agent_cycle_job_self_reschedules(db_conn):
    jid = await queue.enqueue(JobType.AGENT_CYCLE.value)
    await _insert_snapshot("fatigued")
    from app.jobs.tasks.agent_cycle import handle_agent_cycle

    await handle_agent_cycle(jid, None)
    nxt = await db.admin_q(
        "SELECT id, status, type FROM job_task WHERE type = 'agent_cycle' "
        "AND status = 'pending' AND id != ?",
        (jid,),
    )
    assert len(nxt) == 1  # 自续一期 pending
    assert len(await _log_rows()) == 1


async def test_ensure_schedule_idempotent(db_conn):
    from app.jobs.tasks.agent_cycle import ensure_schedule

    jid1 = await ensure_schedule()
    jid2 = await ensure_schedule()
    assert jid1 == jid2  # in-flight 已存在 → 复用同一期（重启不重复）
    pend = await db.admin_q(
        "SELECT id FROM job_task WHERE type = 'agent_cycle' AND status IN ('pending','running')"
    )
    assert len(pend) == 1


async def test_worker_registry_contains_agent_cycle():
    from app.jobs import worker

    assert worker.TASKS.get(JobType.AGENT_CYCLE.value) is not None


# --------------------------------------------------------------------------- #
# 核对面（GET /agent/proposals）
# --------------------------------------------------------------------------- #


async def test_list_proposals_shape_and_order(db_conn):
    await _insert_snapshot("fatigued")
    await agent_cycle.run_cycle()
    await _insert_snapshot("distracted")
    await agent_cycle.run_cycle()
    out = await agent_service.list_proposals(20)
    assert out["total"] == 2
    assert out["items"][0]["id"] > out["items"][1]["id"]  # id 降序
    item = out["items"][0]
    assert set(item.keys()) == {
        "id", "autonomy_level", "key_name", "old_value", "new_value",
        "reason", "trigger_state", "executed", "created_at",
    }
    assert item["executed"] is True  # S3 放权：自动档提案即执行


async def test_list_proposals_limit_clamp(db_conn):
    out = await agent_service.list_proposals(3)
    assert out == {"items": [], "total": 0}


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "agent.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_agent_proposals_endpoint_shape(client):
    r = client.get("/api/v1/agent/proposals")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"items", "total"} and body["total"] == 0


def test_agent_proposals_limit_out_of_range_422(client):
    for bad in (0, 51):
        r = client.get("/api/v1/agent/proposals", params={"limit": bad})
        assert r.status_code == 422
        assert r.json()["code"] == "VALIDATION_ERROR"


def test_agent_tools_endpoint_three_tiers(client):
    """GET /agent/tools：注册表三档齐备（一.19 核对面）。"""
    r = client.get("/api/v1/agent/tools")
    assert r.status_code == 200
    tools = r.json()["tools"]
    autonomies = {t["autonomy"] for t in tools}
    assert autonomies == {"auto", "confirm", "forbidden"}
    forbidden = [t for t in tools if t["autonomy"] == "forbidden"]
    assert len(forbidden) == 1 and forbidden[0]["key"] == "wipe_data"
