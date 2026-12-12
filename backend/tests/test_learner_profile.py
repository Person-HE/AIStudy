"""S1 learner 域单测（画像面）。

覆盖：
- 空态：全 0 指标 + 低频静默/待检验标签 + refreshed=true（首算落库）。
- 24h 内重复 GET：零写（refreshed=false，行数不变）。
- 过期（updated_at >24h）：触发重算 upsert（单行 unique）。
- 规则面：周检验数据 → 检验扎实；行为计数 → 高频/平稳/低频分档；
  state_snapshot 最新会话态 → 会话态标签。
- 隔离与形状：metrics 数值面；GET /learner/profile 端点形状。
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
from app.modules.learner import profile as learner_profile

_CST = ZoneInfo("Asia/Shanghai")
_ISO = "%Y-%m-%dT%H:%M:%SZ"
_NOW_UTC = datetime.now(timezone.utc)


def _ts_ago(hours: float) -> str:
    return (_NOW_UTC - timedelta(hours=hours)).strftime(_ISO)


def _cst_week_label() -> str:
    iso = datetime.now(tz=_CST).date().isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


async def _insert_event(user_id: int, event_type: str, minutes_ago: float) -> None:
    await db.admin_execute(
        "INSERT INTO behavior_event (user_id, event_type, page_path, ts) VALUES (?, ?, '/learn/1', ?)",
        (user_id, event_type, (_NOW_UTC - timedelta(minutes=minutes_ago)).strftime(_ISO)),
    )


async def _profile_rows() -> list[dict[str, Any]]:
    return await db.admin_q("SELECT id, tags, updated_at FROM learner_profile WHERE user_id = 1")


# --------------------------------------------------------------------------- #
# 空态 / 刷新口径
# --------------------------------------------------------------------------- #


async def test_profile_empty_zero_metrics_first_refresh(db_conn):
    out = await learner_profile.get_profile()
    assert out["refreshed"] is True
    assert out["metrics"] == {
        "study_minutes_day": 0,
        "points_mastered_week": 0,
        "checks_done_week": 0,
        "check_pass_rate_week": 0.0,
        "events_24h": 0,
        "focus_losses_24h": 0,
    }
    assert "低频静默" in out["tags"] and "待检验" in out["tags"]
    assert out["updated_at"] is not None
    assert out["basis"]["sources"] == ["records/day", "records/week", "behavior/24h", "state/latest"]


async def test_profile_second_call_within_24h_zero_write(db_conn):
    await learner_profile.get_profile()
    out2 = await learner_profile.get_profile()
    assert out2["refreshed"] is False
    rows = await _profile_rows()
    assert len(rows) == 1  # 24h 内零写


async def test_profile_stale_after_24h_refreshes_upsert(db_conn):
    await learner_profile.get_profile()
    stale = (_NOW_UTC - timedelta(hours=25)).strftime(_ISO)
    await db.admin_execute(
        "UPDATE learner_profile SET updated_at = ? WHERE user_id = 1", (stale,)
    )
    out = await learner_profile.get_profile()
    assert out["refreshed"] is True
    rows = await _profile_rows()
    assert len(rows) == 1  # 单行 upsert（unique 索引）不增生
    assert rows[0]["updated_at"] is not None


async def test_profile_tags_capped_at_six(db_conn):
    """标签上限 6 枚（迁移注释口径）。"""
    for m in range(110):  # events ≥100 → 高频活跃
        await _insert_event(1, "click", 1.0 + m * 0.005)
    out = await learner_profile.get_profile()
    assert len(out["tags"]) <= 6


# --------------------------------------------------------------------------- #
# 规则面
# --------------------------------------------------------------------------- #


async def test_profile_solid_checks_tag_from_week_record(db_conn):
    await db.admin_execute(
        "INSERT INTO learning_record (user_id, period_type, period_value, points_mastered, "
        "checks_done, check_pass_rate, created_at) VALUES (1, 'week', ?, 2, 4, 1.0, ?)",
        (_cst_week_label(), _ts_ago(1)),
    )
    out = await learner_profile.get_profile()
    assert "检验扎实" in out["tags"]
    assert out["metrics"]["checks_done_week"] == 4
    assert out["metrics"]["check_pass_rate_week"] == 1.0
    assert out["metrics"]["points_mastered_week"] == 2


async def test_profile_activity_tiers(db_conn):
    """24h 事件分档：≥100 高频活跃 / ≥10 平稳参与。"""
    for m in range(12):
        await _insert_event(1, "click", 10.0 + m * 0.01)
    out = await learner_profile.get_profile()
    assert "平稳参与" in out["tags"] and out["metrics"]["events_24h"] == 12


async def test_profile_state_tag_from_latest_snapshot(db_conn):
    await db.admin_execute(
        "INSERT INTO state_snapshot (user_id, session_state, prev_state, focus, fatigue, "
        "engagement, frustration, created_at) VALUES (1, 'flow', NULL, 0.9, 0.1, 0.9, 0.0, ?)",
        (_ts_ago(1),),
    )
    out = await learner_profile.get_profile()
    assert "易入专注" in out["tags"]


async def test_profile_focus_losses_counted(db_conn):
    await _insert_event(1, "focus_loss", 5.0)
    await _insert_event(1, "focus_loss", 7.0)
    out = await learner_profile.get_profile()
    assert out["metrics"]["focus_losses_24h"] == 2


async def test_profile_user_isolation(db_conn):
    """邻座用户行为不进本位画像。"""
    for m in range(12):
        await db.admin_execute(
            "INSERT INTO behavior_event (user_id, event_type, page_path, ts) VALUES (2, 'click', '/x', ?)",
            ((_NOW_UTC - timedelta(minutes=10.0 + m)).strftime(_ISO),),
        )
    out = await learner_profile.get_profile()
    assert out["metrics"]["events_24h"] == 0
    assert "低频静默" in out["tags"]


# --------------------------------------------------------------------------- #
# 端点形状（TestClient）
# --------------------------------------------------------------------------- #


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "learner_profile.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_learner_profile_endpoint_shape(client):
    r = client.get("/api/v1/learner/profile")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) >= {"tags", "metrics", "basis", "updated_at", "refreshed"}
    assert isinstance(body["tags"], list) and body["refreshed"] is True
    # 落库面复核：tags/metrics JSON 序列化可读
    row = client.get("/api/v1/learner/profile").json()
    assert row["refreshed"] is False  # 24h 内零写
