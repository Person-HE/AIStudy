"""S1 learner 域单测（状态/时间线面）。

覆盖：
- 迁移 0002：适配域 5 表全建 + 通用约定列（user_id NOT NULL/created_at/deleted_at）。
- GET /learner/state：空态全 0 向量→normal+首写快照；无跃迁零写（幂等）；
  跃迁追加 prev_state；EWMA 规则面（distracted/frustrated 场景）。
- GET /learner/timeline：空窗全 0 桶；计数正确；user_id 隔离；minutes 越界 422 #1。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.modules.learner import state as learner_state
from app.modules.learner import timeline as learner_timeline

_ISO = "%Y-%m-%dT%H:%M:%SZ"

AGENT_TABLES = (
    "state_snapshot",
    "adaptation_log",
    "learner_profile",
    "policy_rule",
    "item_pool",
)


def _ts_ago(minutes: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).strftime(_ISO)


async def _insert_event(
    user_id: int,
    event_type: str,
    minutes_ago: float,
    meta: dict[str, Any] | None = None,
) -> None:
    await db.admin_execute(
        "INSERT INTO behavior_event (user_id, event_type, page_path, ts, meta) "
        "VALUES (?, ?, '/learn/1', ?, ?)",
        (
            user_id,
            event_type,
            _ts_ago(minutes_ago),
            json.dumps(meta, ensure_ascii=False) if meta else None,
        ),
    )


# --------------------------------------------------------------------------- #
# 迁移 0002（S1：5 表全建结构）
# --------------------------------------------------------------------------- #


async def test_migration_0002_creates_five_agent_tables(db_conn):
    for t in AGENT_TABLES:
        rows = await db.admin_q(
            "SELECT name FROM sqlite_master WHERE type='table' AND name = ?", (t,)
        )
        assert rows != [], f"缺表 {t}"


async def test_migration_0002_tables_carry_common_columns(db_conn):
    """constitution 二.8：user_id NOT NULL + created_at（+ deleted_at 软删）。"""
    for t in AGENT_TABLES:
        cols = {
            r["name"]: dict(r)
            for r in await db.admin_q(f"PRAGMA table_info({t})")  # 表名来自测试常量
        }
        assert "user_id" in cols and cols["user_id"]["notnull"] == 1, t
        assert "created_at" in cols, t
        assert "deleted_at" in cols, t


# --------------------------------------------------------------------------- #
# GET /learner/state
# --------------------------------------------------------------------------- #


async def test_state_empty_all_zero_vector_normal_first_snapshot(db_conn):
    out = await learner_state.compute_state()
    assert out["session_state"] == "normal"
    assert out["snapshot_written"] is True
    assert out["prev_state"] is None
    v = out["vector"]
    assert v == {"focus": 1.0, "fatigue": 0.0, "engagement": 0.0, "frustration": 0.0}
    rows = await db.admin_q("SELECT session_state FROM state_snapshot WHERE user_id = 1")
    assert len(rows) == 1 and rows[0]["session_state"] == "normal"


async def test_state_no_transition_zero_write_idempotent(db_conn):
    await learner_state.compute_state()
    await learner_state.compute_state()
    rows = await db.admin_q("SELECT id FROM state_snapshot WHERE user_id = 1")
    assert len(rows) == 1  # 无跃迁零写（只追加口径）


async def test_state_transition_appends_with_prev_state(db_conn):
    await db.admin_execute(
        "INSERT INTO state_snapshot (user_id, session_state, prev_state, focus, fatigue, "
        "engagement, frustration, created_at) VALUES (1, 'fatigued', NULL, 0.5, 0.9, 0.1, 0.0, ?)",
        (_ts_ago(1),),
    )
    out = await learner_state.compute_state()  # 空窗 → normal ≠ fatigued → 跃迁
    assert out["session_state"] == "normal"
    assert out["snapshot_written"] is True
    assert out["prev_state"] == "fatigued"
    rows = await db.admin_q(
        "SELECT session_state, prev_state FROM state_snapshot WHERE user_id = 1 ORDER BY id"
    )
    assert len(rows) == 2 and rows[1]["session_state"] == "normal"


async def test_state_distracted_by_sustained_focus_losses(db_conn):
    """相邻两桶各 1 次 focus_loss + 高活跃 → focus 低、engagement 达标 → distracted。"""
    await _insert_event(1, "focus_loss", 2.0, {"duration_ms": 120000, "trigger": "idle"})
    await _insert_event(1, "focus_loss", 7.0, {"duration_ms": 200000, "trigger": "idle"})
    for i in range(10):
        await _insert_event(1, "click", 1.0 + i * 0.01, {"x": 1, "y": 1, "target_tag": "button"})
    out = await learner_state.compute_state()
    assert out["session_state"] == "distracted"
    assert out["vector"]["focus"] <= 0.4
    assert out["vector"]["engagement"] >= 0.3


async def test_state_frustrated_by_burst_losses(db_conn):
    """全窗口 12 桶持续 focus_loss（各 4 次 → 桶 frustration=0.9）→ EWMA ≥0.6 → frustrated。"""
    for b in range(12):  # 桶 0..11（旧→新），每桶 4 次
        for k in range(4):
            await _insert_event(1, "focus_loss", 60.0 - (b + 1) * 5.0 + k * 0.01,
                                {"duration_ms": 90000, "trigger": "idle"})
    out = await learner_state.compute_state()
    assert out["session_state"] == "frustrated"
    assert out["vector"]["frustration"] >= 0.6


async def test_state_basis_records_aggregate_counts(db_conn):
    """basis 只存聚合计数（无任何正文内容）。"""
    await _insert_event(1, "focus_loss", 2.0)
    await _insert_event(1, "intervention", 3.0, {"intervention_id": 9})
    out = await learner_state.compute_state()
    rows = await db.admin_q("SELECT basis FROM state_snapshot WHERE user_id = 1 ORDER BY id DESC")
    basis = json.loads(rows[0]["basis"])
    assert basis["events"] == 2 and basis["focus_losses"] == 1 and basis["interventions"] == 1


# --------------------------------------------------------------------------- #
# GET /learner/timeline
# --------------------------------------------------------------------------- #


async def test_timeline_empty_zero_buckets(db_conn):
    out = await learner_timeline.get_timeline(60)
    assert out["minutes"] == 60 and out["bucket_seconds"] == 300
    assert len(out["buckets"]) == 12
    assert all(b["counts"] == {} for b in out["buckets"])
    assert out["event_total"] == 0


async def test_timeline_counts_and_order(db_conn):
    await _insert_event(1, "click", 2.0)
    await _insert_event(1, "click", 2.5)
    await _insert_event(1, "dwell", 3.0, {"duration_ms": 5000})
    await _insert_event(1, "focus_loss", 8.0)
    out = await learner_timeline.get_timeline(60)
    assert out["event_total"] == 4
    newest = out["buckets"][-1]  # 桶升序，最后=最新 5 分钟
    assert newest["counts"] == {"click": 2, "dwell": 1}
    assert out["buckets"][-2]["counts"] == {"focus_loss": 1}


async def test_timeline_user_isolation(db_conn):
    await _insert_event(2, "click", 2.0)  # 邻座用户
    await _insert_event(1, "dwell", 1.0, {"duration_ms": 1000})
    out = await learner_timeline.get_timeline(60)
    assert out["event_total"] == 1
    assert out["buckets"][-1]["counts"] == {"dwell": 1}


async def test_timeline_window_clamp(db_conn):
    out = await learner_timeline.get_timeline(1440)
    assert out["minutes"] == 1440 and len(out["buckets"]) == 288


# --------------------------------------------------------------------------- #
# 端点形状 + 参数管网（TestClient）
# --------------------------------------------------------------------------- #


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "learner.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_learner_endpoints_shape(client):
    r = client.get("/api/v1/learner/state")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) >= {"session_state", "vector", "snapshot_written", "computed_at"}
    assert set(body["vector"].keys()) == {"focus", "fatigue", "engagement", "frustration"}

    r2 = client.get("/api/v1/learner/timeline")
    assert r2.status_code == 200
    t = r2.json()
    assert set(t.keys()) >= {"minutes", "bucket_seconds", "buckets", "event_total"}
    assert t["minutes"] == 60


def test_learner_timeline_minutes_out_of_range_422(client):
    for bad in (4, 1441):
        r = client.get("/api/v1/learner/timeline", params={"minutes": bad})
        assert r.status_code == 422
        assert r.json()["code"] == "VALIDATION_ERROR"
