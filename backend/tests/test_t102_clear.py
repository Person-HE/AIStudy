"""T-102 清除行为数据测试（契约 §11 clear-events + 10-dataops-domain.md T-102 验收 3 条）。

rule 1 {confirm:true}（非 true→400 #39 零副作用）；rule 2 清前快照（preclear-*.db 同步落盘，
失败→500 #43 不清除）+ 物理 DELETE 仅 behavior_event（其余表计数不变）；rule 3 {deleted_count}。
测试口径与 test_t104 同源：tmp DB + 备份同侧隔离 + claim no-op（worker 不抢队列，直调语义）。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t102.db")
    import app.jobs.queue as queue_mod

    async def _no_claim(limit: int = 2):
        return []

    monkeypatch.setattr(queue_mod, "claim", _no_claim)
    with TestClient(main_mod.app) as c:
        yield c


def _post(client: TestClient, body: Any):
    return client.post("/api/v1/data/clear-events", json=body)


async def _seed_flow() -> None:
    """异步段：种 behavior_event 4 行 + 成 Achievement/learning_record/check_session 三类各 1 行。

    种 SQL 均带 :user_id 占位（data 层租户闸 R6——业务入口禁裸 SQL）。
    """
    from app.core import db

    for i in range(4):
        await db.execute(
            "INSERT INTO behavior_event (user_id, event_type, page_path, ts) "
            "VALUES (:user_id, 'click', '/learn', :ts)",
            {"ts": f"2026-10-21T00:00:{i:02d}Z"},
        )
    await db.execute(
        "INSERT INTO achievement (user_id, level, exp, attributes, badges, progress, updated_at, created_at) "
        "VALUES (:user_id, 1, 10.0, '{}', '[]', 0.0, '2026-10-21T09:00:00Z', '2026-10-21T09:00:00Z')",
        {},
    )
    await db.execute(
        "INSERT INTO learning_record (user_id, period_type, period_value, study_minutes, created_at) "
        "VALUES (:user_id, 'day', '2026-10-21', 25, '2026-10-21T20:00:00Z')",
        {},
    )
    cur = await db.q_one(
        "INSERT INTO knowledge_base (user_id, name, created_at) "
        "VALUES (:user_id, 'kb-clear', '2026-10-21T00:00:00Z') RETURNING id",
        {},
    )
    kb_id = int(cur["id"])
    goal = await db.q_one(
        "INSERT INTO goal (user_id, description, kb_id, status, created_at) "
        "VALUES (:user_id, '目标：联考数学 30 分提升', :kb, 'active', '2026-10-21T00:00:00Z') RETURNING id",
        {"kb": kb_id},
    )
    kp = await db.q_one(
        "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
        "VALUES (:user_id, :kb, 'kp-a', '一次函数', 0, '2026-10-21T00:00:00Z') RETURNING id",
        {"kb": kb_id},
    )
    path = await db.q_one(
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
        "VALUES (:user_id, :kp, 'lp-a', 8, '待检', 0, '2026-10-21T00:00:00Z') RETURNING id",
        {"kp": int(kp["id"])},
    )
    await db.execute(
        "INSERT INTO check_session (user_id, lp_id, mode, mode_source, status, content, started_at, created_at) "
        "VALUES (:user_id, :lp, 'quiz', 'ai', 'running', '[]', '2026-10-21T01:00:00Z', '2026-10-21T01:00:00Z')",
        {"lp": int(path["id"])},
    )


def _seed(client: TestClient) -> None:
    client.portal.call(_seed_flow)  # type: ignore[union-attr]


def _counts(db_path: Path) -> dict[str, int]:
    con = sqlite3.connect(str(db_path))
    try:
        counts = ("behavior_event", "achievement", "learning_record", "check_session",
                  "knowledge_base", "knowledge_point", "learning_point", "goal")
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in counts}
    finally:
        con.close()


def test_missing_or_false_confirm_400_snapshotless(client, tmp_path: Path) -> None:
    _seed(client)
    for body in ({}, {"confirm": False}, {"confirm": "true"}):
        res = _post(client, body)
        assert res.status_code == 400
        data = res.json()
        assert data["code"] == "CONFIRM_REQUIRED"
        assert data["message"] == "请确认操作"
    assert not list((tmp_path / "backups").glob("preclear-*"))
    c = _counts(tmp_path / "t102.db")
    assert c["behavior_event"] == 4  # 零删除零副作用


def test_clear_success_snapshot_and_single_table(client, tmp_path: Path) -> None:
    _seed(client)
    res = _post(client, {"confirm": True})
    assert res.status_code == 200
    data = res.json()
    assert data == {"deleted_count": 4}  # 契约体非嵌套（B17）
    snaps = list((tmp_path / "backups").glob("preclear-*.db"))
    assert len(snaps) == 1
    con = sqlite3.connect(str(snaps[0]))
    try:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT COUNT(*) FROM behavior_event").fetchone()[0] == 4
    finally:
        con.close()
    after = _counts(tmp_path / "t102.db")
    assert after["behavior_event"] == 0
    assert after["achievement"] == 1  # AC-016-2 成就保留
    assert after["learning_record"] == 1  # 学习记录保留
    assert after["check_session"] == 1  # 检验数据保留
    assert (after["knowledge_base"], after["knowledge_point"], after["learning_point"], after["goal"]) == (1, 1, 1, 1)


def test_delete_only_behavior_event_scope(client, tmp_path: Path) -> None:
    """验收 3 删除范围 = 恰 behavior_event 一表（变更对照）。"""
    _seed(client)
    before = _counts(tmp_path / "t102.db")
    _post(client, {"confirm": True})
    after = _counts(tmp_path / "t102.db")
    changed = [t for t in before if before[t] != after[t]]
    assert changed == ["behavior_event"]


def test_backup_failure_500_no_deletion(client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed(client)
    from app.core import backup

    async def boom(tag: str = backup.TAG_DAILY, **_kw: Any):
        raise RuntimeError("disk full")

    monkeypatch.setattr(backup, "create_backup", boom)
    res = _post(client, {"confirm": True})
    assert res.status_code == 500
    data = res.json()
    assert data["code"] == "BACKUP_FAILED"
    assert data["message"] == "备份失败"
    assert not list((tmp_path / "backups").glob("preclear-*"))
    assert _counts(tmp_path / "t102.db")["behavior_event"] == 4  # 备份失败不清除


def test_clear_interacts_with_export_router_face(client) -> None:  # noqa: ARG001
    paths = sorted(r.path for r in main_mod.data_router.routes)
    assert paths == ["/data/clear-events", "/data/export", "/data/records", "/data/restore"]  # 契约 §11 四端点（restore=T-103、records=T-107）
