"""T-107 数据档案删除联用例（10-dataops-domain.md T-107 验收 1~4）。

- scope=learning：学习档案全软删（deleted_at=now、逐表计数），behavior_event 不动；
  restore_until≈now+30d；行可经 POST /data/restore 恢复（kb→树四层 NULL）。
- scope=behavior：preclear 快照存 + behavior_event 物理删 + 成就不动（AC-016-2）。
- scope=all：两档合并（软删+物理删计数二合一）。
- 靶面：无 confirm → 400 #39；scope=x → 422 #1 field=scope；路由面恰四端点。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t107.db")
    monkeypatch.setattr(main_mod, "DATA_DIR", tmp_path / "t107data")
    import app.jobs.queue as queue_mod

    async def _no_claim(limit: int = 2):
        return []

    monkeypatch.setattr(queue_mod, "claim", _no_claim)
    with TestClient(main_mod.app) as c:
        yield c


def _iso(offset_s: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_s)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


async def _seed_flow() -> None:
    """混合档案：behavior 3 行 + 学习链（goal/kb→doc/kp→lp/check/record/ach/aiconv）。"""
    from app.core import db

    for i in range(3):
        await db.execute(
            "INSERT INTO behavior_event (user_id, event_type, page_path, ts) "
            "VALUES (:user_id, 'click', '/learn', :ts)",
            {"ts": f"2026-10-21T00:00:{i:02d}Z"},
        )
    goal = await db.q_one(
        "INSERT INTO goal (user_id, description, status, created_at) "
        "VALUES (:user_id, '目标 A', 'active', '2026-10-01T00:00:00Z') RETURNING id", {})
    kb = await db.q_one(
        "INSERT INTO knowledge_base (user_id, name, created_at) "
        "VALUES (:user_id, 'kb-x', '2026-10-01T00:00:00Z') RETURNING id", {})
    doc = await db.q_one(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, status, created_at) "
        "VALUES (:user_id, :k, 'note', 'doc-a', 'ready', '2026-10-01T00:00:00Z') RETURNING id",
        {"k": int(kb["id"])},
    )
    kp = await db.q_one(
        "INSERT INTO knowledge_point (user_id, kb_id, doc_id, title, summary, order_index, created_at) "
        "VALUES (:user_id, :k, :d, 'kp-a', 's', 0, '2026-10-01T00:00:00Z') RETURNING id",
        {"k": int(kb["id"]), "d": int(doc["id"])},
    )
    lp = await db.q_one(
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
        "VALUES (:user_id, :kp, 'lp-a', 5, '学习中', 0, '2026-10-01T00:00:00Z') RETURNING id",
        {"kp": int(kp["id"])},
    )
    await db.execute(
        "INSERT INTO check_session (user_id, lp_id, mode, mode_source, status, content, started_at, created_at) "
        "VALUES (:user_id, :lp, 'quiz', 'ai', 'running', '[]', '2026-10-01T01:00:00Z', '2026-10-01T01:00:00Z')",
        {"lp": int(lp["id"])},
    )
    await db.execute(
        "INSERT INTO learning_record (user_id, period_type, period_value, study_minutes, created_at) "
        "VALUES (:user_id, 'day', '2026-10-21', 25, '2026-10-21T20:00:00Z')", {})
    await db.execute(
        "INSERT INTO achievement (user_id, level, exp, attributes, badges, progress, updated_at, created_at) "
        "VALUES (:user_id, 2, 120.0, '{}', '[]', 0.0, '2026-10-21T09:00:00Z', '2026-10-21T09:00:00Z')", {})
    await db.execute(
        "INSERT INTO ai_conversation (user_id, session_id, ref_type, ref_id, role, content, created_at) "
        "VALUES (:user_id, 'sess-a', 'kb', :ref, 'user', '[]', '2026-10-21T03:00:00Z')",
        {"ref": int(kb["id"])},)
    await db.execute(
        "INSERT INTO notification (user_id, title, body, channel, status, created_at) "
        "VALUES (:user_id, '复习提醒', '该复习了', 'inapp', 'unread', '2026-10-21T06:00:00Z')", {})


def _counts(db_path: Path) -> dict[str, int]:
    con = sqlite3.connect(str(db_path))
    try:
        tables = ("behavior_event", "goal", "knowledge_base", "knowledge_doc",
                  "knowledge_point", "learning_point", "check_session",
                  "learning_record", "achievement", "ai_conversation", "notification")
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    finally:
        con.close()


def _soft_counts(db_path: Path) -> dict[str, int]:
    con = sqlite3.connect(str(db_path))
    try:
        tables = ("goal", "knowledge_base", "knowledge_doc", "knowledge_point",
                  "learning_point", "check_session", "learning_record", "achievement",
                  "ai_conversation", "notification")
        return {t: con.execute(f"SELECT COUNT(*) FROM {t} WHERE deleted_at IS NOT NULL").fetchone()[0]
                for t in tables}
    finally:
        con.close()


def test_learning_scope_soft_delete_and_restore(client: TestClient) -> None:  # noqa: ARG001
    client.portal.call(_seed_flow)
    dbp = Path(client.portal.call(_db_path_flow))
    resp = client.request("DELETE", "/api/v1/data/records",
                          json={"confirm": True, "scope": "learning"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert sorted(body) == ["restore_until", "soft_deleted"]
    sd = body["soft_deleted"]
    # 行数可回看：软删计数=本族种子逐表（behavior 不在其列）
    for t in ("goal", "knowledge_base", "knowledge_doc", "knowledge_point",
              "learning_point", "check_session", "learning_record", "achievement",
              "ai_conversation", "notification"):
        assert sd.get(t, 0) == 1, (t, sd)

    until = datetime.strptime(body["restore_until"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    delta = (until - datetime.now(timezone.utc)).total_seconds()
    assert abs(delta - 30 * 24 * 3600) < 60  # restore_until=now+30d（D2）

    # behavior_event 不动（验收 1），学习档案全软删
    counts = _counts(dbp)
    assert counts["behavior_event"] == 3
    soft = _soft_counts(dbp)
    assert all(v == 1 for v in soft.values())

    # 行数可 restore（rule 3）：kb 行经 POST /data/restore → 树四层 deleted_at=NULL
    async def _restore_flow() -> dict[str, int]:
        from app.core import db

        kb_id = (await db.q_one(
            "SELECT id FROM knowledge_base WHERE user_id = :user_id AND name = 'kb-x'", {}))["id"]
        resp = None
        return {"kb_id": int(kb_id)}

    kb_id = client.portal.call(_restore_flow)["kb_id"]
    rresp = client.post("/api/v1/data/restore", json={"target_id": kb_id, "table": "knowledge_base"})
    assert rresp.status_code == 204
    soft2 = _soft_counts(dbp)
    assert soft2["knowledge_base"] == 0 and soft2["knowledge_doc"] == 0
    assert soft2["learning_point"] == 0
    assert soft2["check_session"] == 1  # 非 KB 树族不级联


def test_behavior_scope_snapshot_and_physical(client: TestClient, tmp_path: Path) -> None:  # noqa: ARG001
    client.portal.call(_seed_flow)
    dbp = Path(client.portal.call(_db_path_flow))

    resp = client.request("DELETE", "/api/v1/data/records",
                          json={"confirm": True, "scope": "behavior"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["soft_deleted"] == {"behavior_event": 3}  # 物理删计数并入（B17 形状）
    counts = _counts(dbp)
    assert counts["behavior_event"] == 0
    assert counts["achievement"] == 1  # 成就不动（AC-016-2）

    backups = dbp.parent / "backups"
    files = list(backups.glob("preclear-*.db"))
    assert files, "preclear 快照未落盘"  # 验收 2：快照存在
    con = sqlite3.connect(str(files[0]))
    try:
        n = con.execute("SELECT COUNT(*) FROM behavior_event").fetchone()[0]
        assert n == 3  # 快照回读=删前行为数
    finally:
        con.close()


def test_all_scope_merges_both(client: TestClient) -> None:  # noqa: ARG001
    client.portal.call(_seed_flow)
    dbp = Path(client.portal.call(_db_path_flow))

    resp = client.request("DELETE", "/api/v1/data/records",
                          json={"confirm": True, "scope": "all"})
    assert resp.status_code == 200, resp.text
    sd = resp.json()["soft_deleted"]
    assert sd["behavior_event"] == 3  # 合并部分一：物理删
    for t in ("goal", "knowledge_base", "check_session", "achievement"):
        assert sd.get(t, 0) == 1  # 合并部分二：软删
    counts = _counts(dbp)
    soft = _soft_counts(dbp)
    assert counts["behavior_event"] == 0 and soft["goal"] == 1


def test_contract_gates_and_face(client: TestClient) -> None:  # noqa: ARG001
    resp = client.request("DELETE", "/api/v1/data/records",
                          json={"confirm": False, "scope": "learning"})
    assert resp.status_code == 400 and resp.json()["code"] == "CONFIRM_REQUIRED"
    resp = client.request("DELETE", "/api/v1/data/records", json={"scope": "learning"})  # 缺 confirm
    assert resp.status_code == 400
    resp = client.request("DELETE", "/api/v1/data/records",
                          json={"confirm": True, "scope": "x"})
    assert resp.status_code == 422 and resp.json()["code"] == "VALIDATION_ERROR"
    assert resp.json()["details"] == {"field": "scope"}

    paths = sorted(r.path for r in main_mod.data_router.routes)
    assert paths == ["/data/clear-events", "/data/export", "/data/records", "/data/restore"]


async def _db_path_flow() -> str:
    import app.main as main_mod

    return str(main_mod.DB_PATH)
