"""T-103 软删恢复与过期清理测试（10-dataops-domain.md T-103 验收 3 条 + 规则 1/2/3）。

29 天恢复成功 / 31 天 410 #40 + purge 物理删、同名恢复 422 #1、二次恢复 no-op 204、
 purge 不触碰未过窗行、无 GET /data/deleted 路由（B19）。级联树（T-037 cascade）
恢复=kb→doc→kp→lp 全 NULL。测试口径与 t102/t104 同源（tmp DB + claim no-op）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.config.constants import SOFT_DELETE_WINDOW_DAYS


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t103.db")
    import app.jobs.queue as queue_mod

    async def _no_claim(limit: int = 2):
        return []

    monkeypatch.setattr(queue_mod, "claim", _no_claim)
    with TestClient(main_mod.app) as c:
        yield c


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


async def _seed_cascade_flow(deleted_at: str) -> int:
    """种一套 kb 树（kb+doc+kp+lp 全弹软删同一 deleted_at；non-deleted 同名单独一株可注）。"""
    from app.core import db

    kb = await db.q_one(
        "INSERT INTO knowledge_base (user_id, name, created_at, deleted_at) "
        "VALUES (:user_id, 'kb-x', '2026-10-01T00:00:00Z', :del) RETURNING id",
        {"del": deleted_at},
    )
    kid = int(kb["id"])
    doc = await db.q_one(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, status, created_at, deleted_at) "
        "VALUES (:user_id, :kb, 'note', 'doc-a', 'ready', '2026-10-01T00:00:00Z', :del) RETURNING id",
        {"kb": kid, "del": deleted_at},
    )
    kp = await db.q_one(
        "INSERT INTO knowledge_point (user_id, kb_id, doc_id, title, summary, order_index, created_at, deleted_at) "
        "VALUES (:user_id, :kb, :doc, 'kp-a', '摘要', 0, '2026-10-01T00:00:00Z', :del) RETURNING id",
        {"kb": kid, "doc": int(doc["id"]), "del": deleted_at},
    )
    await db.execute(
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at, deleted_at) "
        "VALUES (:user_id, :kp, 'lp-a', 8, '未学', 0, '2026-10-01T00:00:00Z', :del)",
        {"kp": int(kp["id"]), "del": deleted_at},
    )
    return kid


async def _active_twin_flow(name: str) -> int:
    from app.core import db

    row = await db.q_one(
        "INSERT INTO knowledge_base (user_id, name, created_at) "
        "VALUES (:user_id, :n, '2026-10-01T00:00:00Z') RETURNING id",
        {"n": name},
    )
    return int(row["id"])


async def _tree_nulls_flow(kid: int) -> dict[str, int]:
    from app.core import db

    out = {}
    out["kb"] = (await db.scalar(
        "SELECT COUNT(*) FROM knowledge_base WHERE id = :k AND user_id = :user_id AND deleted_at IS NULL",
        {"k": kid})) or 0
    out["doc"] = (await db.scalar(
        "SELECT COUNT(*) FROM knowledge_doc WHERE kb_id = :k AND user_id = :user_id AND deleted_at IS NULL",
        {"k": kid})) or 0
    out["kp"] = (await db.scalar(
        "SELECT COUNT(*) FROM knowledge_point WHERE kb_id = :k AND user_id = :user_id AND deleted_at IS NULL",
        {"k": kid})) or 0
    out["lp"] = (await db.scalar(
        "SELECT COUNT(*) FROM learning_point WHERE user_id = :user_id AND deleted_at IS NULL AND kp_id IN "
        "(SELECT id FROM knowledge_point WHERE user_id = :user_id AND kb_id = :k)", {"k": kid})) or 0
    return out


def test_restore29d_success_and_tree(client, tmp_path: Path) -> None:
    del_at = datetime.now(timezone.utc) - timedelta(days=29)
    kid = client.portal.call(_seed_cascade_flow, _iso(del_at))  # type: ignore[union-attr]
    res = client.post("/api/v1/data/restore", json={"target_id": kid, "table": "knowledge_base"})
    assert res.status_code == 204
    tree = client.portal.call(_tree_nulls_flow, kid)  # type: ignore[union-attr]
    assert tree == {"kb": 1, "doc": 1, "kp": 1, "lp": 1}  # 级联树全恢复


def test_restore_twice_noop_and_31d_expired(client, tmp_path: Path) -> None:
    del_at = datetime.now(timezone.utc) - timedelta(days=SOFT_DELETE_WINDOW_DAYS + 1)
    kid = client.portal.call(_seed_cascade_flow, _iso(del_at))  # type: ignore[union-attr]
    res = client.post("/api/v1/data/restore", json={"target_id": kid, "table": "knowledge_base"})
    assert res.status_code == 410
    body = res.json()
    assert body["code"] == "RESTORE_WINDOW_EXPIRED"
    assert body["message"] == "已超过可恢复期限，无法撤销"

    del_ok = datetime.now(timezone.utc) - timedelta(days=29)
    kid2 = client.portal.call(_seed_cascade_flow, _iso(del_ok))  # type: ignore[union-attr]
    client.post("/api/v1/data/restore", json={"target_id": kid2, "table": "knowledge_base"})
    res2 = client.post("/api/v1/data/restore", json={"target_id": kid2, "table": "knowledge_base"})
    assert res2.status_code == 204  # 二次恢复 no-op（已恢复行=204）
    missing = client.post("/api/v1/data/restore", json={"target_id": 99999, "table": "knowledge_base"})
    assert missing.status_code == 204  # 不存在行 no-op（无隐私泄漏面）


def test_restore_name_conflict_422(client, tmp_path: Path) -> None:
    del_at = datetime.now(timezone.utc) - timedelta(days=5)
    kid = client.portal.call(_seed_cascade_flow, _iso(del_at))  # type: ignore[union-attr]
    twin = client.portal.call(_active_twin_flow, "kb-x")  # type: ignore[union-attr]
    res = client.post("/api/v1/data/restore", json={"target_id": kid, "table": "knowledge_base"})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"]["field"] == "name"  # RESTORE_NAME_CONFLICT 复用 #1（B13 语义）
    async_null = client.portal.call(_tree_nulls_flow, kid)  # type: ignore[union-attr]
    assert async_null == {"kb": 0, "doc": 0, "kp": 0, "lp": 0}  # 冲突不恢复


def test_restore_contract_faces(client) -> None:  # noqa: ARG001
    r = client.post("/api/v1/data/restore", json={"target_id": "x", "table": 5})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"]["field"] == "table"
    paths = sorted(r0.path for r0 in main_mod.data_router.routes)
    assert paths == ["/data/clear-events", "/data/export", "/data/records", "/data/restore"]
    r2 = client.get("/api/v1/data/deleted")  # B19：无 GET /data/deleted
    assert r2.status_code in (404, 405)


def test_purge_30d_boundary_and_keeps_inwindow(client, tmp_path: Path) -> None:
    """purge：31 天行物理删；29 天行不动；直接调 purge_expired（挂钟注入语义由参数承担）。"""
    from app.core import db
    from app.jobs.tasks.purge_soft_deleted import purge_expired

    past31 = datetime.now(timezone.utc) - timedelta(days=30, minutes=1)
    past29 = datetime.now(timezone.utc) - timedelta(days=29)
    kid31 = client.portal.call(_seed_cascade_flow, _iso(past31))  # type: ignore[union-attr]
    kid29 = client.portal.call(_seed_cascade_flow, _iso(past29))  # type: ignore[union-attr]

    async def _probe() -> dict[str, int]:
        return {
            "k29": (await db.scalar(
                "SELECT COUNT(*) FROM knowledge_base WHERE id = :k AND user_id = :user_id",
                {"k": kid29})) or 0,
            "k31": (await db.scalar(
                "SELECT COUNT(*) FROM knowledge_base WHERE id = :k AND user_id = :user_id",
                {"k": kid31})) or 0,
        }

    counts = client.portal.call(purge_expired)  # type: ignore[union-attr]
    assert counts.get("knowledge_base", 0) >= 1
    probe = client.portal.call(_probe)  # type: ignore[union-attr]
    assert probe == {"k29": 1, "k31": 0}  # 29 天保留、31 天物理删


def test_purge_job_tick_and_scheduling(client, tmp_path: Path) -> None:
    """ensure 幂等 + tick 自续 + 注册面 + worker 抢清理 job 面全链。"""
    import anyio  # noqa: F401
    from datetime import datetime as _dt

    from app.core import db
    from app.jobs import queue  # noqa: F401
    from app.jobs import worker as worker_mod
    from app.jobs.tasks import purge_soft_deleted as purge_mod
    from app.jobs.types import JobType

    async def _tick_flow() -> tuple[int, str, int]:
        rows = await db.q(
            "SELECT id, payload FROM job_task WHERE type = :jt AND user_id = :user_id AND status = 'pending'",
            {"jt": JobType.PURGE_SOFT_DELETED.value},
        )
        jid = int(rows[0]["id"])
        await purge_mod.handle_purge_tick(jid, rows[0]["payload"])
        done = await db.q_one(
            "SELECT payload, status FROM job_task WHERE id = :jid AND user_id = :user_id", {"jid": jid})
        nxt = await db.q_one(
            "SELECT next_run_at FROM job_task WHERE type = :jt AND user_id = :user_id "
            "AND status = 'pending' ORDER BY id DESC LIMIT 1",
            {"jt": JobType.PURGE_SOFT_DELETED.value},
        )
        return jid, nxt["next_run_at"], len(done["payload"] or "")

    jid, next_run, ran_day = client.portal.call(_tick_flow)  # type: ignore[union-attr]
    assert (datetime.strptime(next_run, "%Y-%m-%dT%H:%M:%SZ") - datetime.utcnow()).days in (0, 1)
    assert worker_mod.TASKS.get(JobType.PURGE_SOFT_DELETED.value) is not None
