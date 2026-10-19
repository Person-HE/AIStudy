"""T-025 计划查询与日清单 API 测试（02-ding-domain.md T-025 验收四条+规则分支）。

today 切片经 monkeypatch plans.service._today_iso 固定"当日"（验收 1 跨日不串）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.modules.plans import service as plans_service
from app.core import db
from app.jobs.types import JobType

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
FAR_FUTURE = "2999-01-01T00:00:00Z"


def _utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _monday() -> str:
    d = datetime.now(timezone.utc).date()
    return (d - timedelta(days=d.weekday())).isoformat()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t025.db")
    with TestClient(main_mod.app) as c:
        yield c


async def _seed_goal(description: str, *, ready: bool) -> int:
    kb = await db.q_one(
        "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, :n, :now) RETURNING id",
        {"n": f"目标：{description}", "now": NOW},
    )
    g = await db.q_one(
        "INSERT INTO goal (user_id, description, source_text, kb_id, created_at) "
        "VALUES (:user_id, :d, '', :kb, :now) RETURNING id",
        {"d": description, "kb": kb["id"], "now": NOW},
    )
    payload = json.dumps({"goal_id": g["id"]})
    await db.q_one(
        "INSERT INTO job_task (user_id, type, payload, status, runs, next_run_at, created_at) "
        "VALUES (:user_id, :t, :p, :st, 0, :nt, :now) RETURNING id",
        {
            "t": JobType.DECOMPOSE.value,
            "p": payload,
            "st": "done" if ready else "pending",
            "nt": FAR_FUTURE if not ready else NOW,
            "now": NOW,
        },
    )
    return g["id"]


async def _seed_plan_tree(goal_id: int, *, points_spec: list[tuple[str, str]]) -> dict:
    """ready 目标落 path/plan/7 日清单/1 KP/若干 LP+关联；points_spec=[(标题, 归属日偏移)]。"""
    kb = await db.scalar("SELECT kb_id FROM goal WHERE id = :g AND user_id = :user_id", {"g": goal_id})
    monday = _monday()
    path = await db.q_one(
        "INSERT INTO learning_path (user_id, goal_id, kp_order, created_at) "
        "VALUES (:user_id, :g, '[]', :now) RETURNING id",
        {"g": goal_id, "now": NOW},
    )
    pl = await db.q_one(
        "INSERT INTO plan (user_id, path_id, week_start, created_at) "
        "VALUES (:user_id, :p, :w, :now) RETURNING id",
        {"p": path["id"], "w": monday, "now": NOW},
    )
    items = {}
    for i in range(7):
        d = (datetime.fromisoformat(monday) + timedelta(days=i)).date()
        it = await db.q_one(
            "INSERT INTO checklist_item (user_id, plan_id, date, done, created_at) "
            "VALUES (:user_id, :p, :d, 0, :now) RETURNING id",
            {"p": pl["id"], "d": d.isoformat(), "now": NOW},
        )
        items[i] = it["id"]
    kp = await db.q_one(
        "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
        "VALUES (:user_id, :kb, 'kp', '', 1, :now) RETURNING id",
        {"kb": kb, "now": NOW},
    )
    await db.execute(
        "UPDATE learning_path SET kp_order = :o WHERE id = :pid AND user_id = :user_id",
        {"o": json.dumps([kp["id"]]), "pid": path["id"]},
    )
    for title, day in points_spec:
        lp = await db.q_one(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (:user_id, :kp, :t, 5, '未学', 1, :now) RETURNING id",
            {"kp": kp["id"], "t": title, "now": NOW},
        )
        await db.execute(
            "INSERT INTO checklist_item_lp (user_id, checklist_item_id, learning_point_id, order_index) "
            "VALUES (:user_id, :ci, :lp, 1)",
            {"ci": items[int(day)], "lp": lp["id"]},
        )
    return {"path_id": path["id"], "plan_id": pl["id"], "kp_id": kp["id"], "items": items}


def test_today_slices_current_day_only(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(plans_service, "_today_iso", lambda: _utc_today())

    async def build():
        gid = await _seed_goal("切片", ready=True)
        spec = [("今日点", str(_today_offset())), ("明日点", str(_today_offset() + 1))]
        tree = await _seed_plan_tree(gid, points_spec=spec)
        return gid, tree

    gid, tree = client.portal.call(build)
    got = client.get("/api/v1/today").json()
    assert got["date"] == _utc_today()
    assert len(got["items"]) == 1  # 跨日不串：只回当日切片
    item = got["items"][0]
    assert item["checklist_item_id"] == tree["items"][_today_offset()]
    assert item["done"] is False
    assert [p["title"] for p in item["points"]] == ["今日点"]
    point = item["points"][0]
    assert set(point) == {"lp_id", "title", "est_minutes", "status", "kb_id"}
    assert point["est_minutes"] == 5 and point["status"] == "未学"
    kb = client.portal.call(
        db.scalar, "SELECT kb_id FROM goal WHERE id = :g AND user_id = :user_id", {"g": gid}
    )
    assert point["kb_id"] == kb  # 专属 KB 透传
    assert got["goals"] == [{"goal_id": gid, "decompose": {"status": "ready"}}]


def _today_offset() -> int:
    return (datetime.fromisoformat(_utc_today()) - datetime.fromisoformat(_monday())).days


def test_today_not_ready_goal_excluded_with_status(client: TestClient):
    async def build():
        gid_ready = await _seed_goal("已拆", ready=True)
        await _seed_plan_tree(gid_ready, points_spec=[("周一A", "0"), ("周一B", "0")])
        gid_pending = await _seed_goal("在拆", ready=False)
        gid_failed = await _seed_goal("拆坏", ready=False)
        row = await db.admin_q(
            "SELECT id AS jid FROM job_task WHERE user_id = 1 AND type = 'decompose' AND payload LIKE ?",
            ('%"goal_id": ' + str(gid_failed) + "%",),
        )
        await db.admin_execute(
            "UPDATE job_task SET status='failed', last_error='DECOMPOSE_FAILED' WHERE id = ?",
            (row[0]["jid"],),
        )
        return gid_ready, gid_pending, gid_failed

    gid_ready, gid_pending, gid_failed = client.portal.call(build)
    got = client.get("/api/v1/today").json()
    today_items_ids = {it["checklist_item_id"] for it in got["items"]}
    assert got["items"], "ready 目标应有当日切片（取决于今天是否周一，仅校验结构）"
    # 未 ready 目标：不进 items，其状态经 goals[] 数组回传（用户裁定 2026-10-19）
    states = {g["goal_id"]: g["decompose"] for g in got["goals"]}
    assert states[gid_pending] == {"status": "pending"}
    assert states[gid_failed] == {"status": "failed", "error_code": "DECOMPOSE_FAILED"}
    assert states[gid_ready]["status"] == "ready"


def test_today_points_order_follows_item_lp_order_index(client: TestClient):
    async def build():
        gid = await _seed_goal("排序", ready=True)
        tree = await _seed_plan_tree(gid, points_spec=[])
        kb = await db.scalar("SELECT kb_id FROM goal WHERE id = :g AND user_id = :user_id", {"g": gid})
        kp = tree["kp_id"]
        monday_item = tree["items"][_today_offset()]
        for order, title in [(2, "第二"), (1, "第一")]:
            lp = await db.q_one(
                "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
                "VALUES (:user_id, :kp, :t, 4, '未学', :oi, :now) RETURNING id",
                {"kp": kb and kp, "t": title, "oi": order, "now": NOW},
            )
            await db.execute(
                "INSERT INTO checklist_item_lp (user_id, checklist_item_id, learning_point_id, order_index) "
                "VALUES (:user_id, :ci, :lp, :oi)",
                {"ci": monday_item, "lp": lp["id"], "oi": order},
            )
        return monday_item

    monday_item = client.portal.call(build)
    got = client.get("/api/v1/today").json()
    item = [it for it in got["items"] if it["checklist_item_id"] == monday_item][0]
    assert [p["title"] for p in item["points"]] == ["第一", "第二"]  # checklist_item_lp.order_index 序


def test_today_empty_when_no_plan(client: TestClient):
    async def build():
        gid = await _seed_goal("无计划", ready=True)  # done job 但无 path/plan
        return gid

    gid = client.portal.call(build)
    got = client.get("/api/v1/today")
    assert got.status_code == 200
    body = got.json()
    assert body["items"] == []  # 空态 200 非 404
    assert body["goals"] == [{"goal_id": gid, "decompose": {"status": "ready"}}]


def test_plans_week_filter(client: TestClient):
    async def build():
        gid = await _seed_goal("周视图", ready=True)
        tree = await _seed_plan_tree(gid, points_spec=[("p", "0")])
        return tree

    tree = client.portal.call(build)
    this_week = f"{datetime.fromisoformat(_monday()).isocalendar().year}-W{datetime.fromisoformat(_monday()).isocalendar().week:02d}"
    got = client.get("/api/v1/plans", params={"week": this_week}).json()
    assert len(got["items"]) == 1
    row = got["items"][0]
    assert set(row) == {"plan_id", "path_id", "week_start", "checklist_count"}
    assert row["plan_id"] == tree["plan_id"] and row["path_id"] == tree["path_id"]
    assert row["week_start"] == _monday()
    assert row["checklist_count"] == 7

    nxt_year = client.get("/api/v1/plans", params={"week": "2030-W01"}).json()
    assert nxt_year["items"] == []
    bad = client.get("/api/v1/plans", params={"week": "203001"})
    assert bad.status_code == 422 and bad.json()["code"] == "VALIDATION_ERROR"  # #1
    allp = client.get("/api/v1/plans").json()
    assert {it["plan_id"] for it in allp["items"]} == {tree["plan_id"]}


def test_patch_checklist_idempotent_and_hook_once(client: TestClient):
    async def build():
        gid = await _seed_goal("勾选", ready=True)
        tree = await _seed_plan_tree(gid, points_spec=[("p", "0")])
        return tree["items"][_today_offset()]

    item_id = client.portal.call(build)
    calls: list[tuple[int, bool]] = []
    monkey_hook = lambda cid, done: calls.append((cid, done))  # noqa: E731
    # 钩子经 service 模块名查找，替换模块属性即生效（T-062 填充前为占位实现）
    original = plans_service.on_checklist_changed
    plans_service.on_checklist_changed = monkey_hook  # type: ignore[assignment]
    try:
        r = client.patch(f"/api/v1/checklist-items/{item_id}", json={"done": True})
        assert r.status_code == 200 and r.json() == {"checklist_item_id": item_id, "done": True}
        r2 = client.patch(f"/api/v1/checklist-items/{item_id}", json={"done": True})
        assert r2.status_code == 200 and r2.json()["done"] is True
    finally:
        plans_service.on_checklist_changed = original  # type: ignore[assignment]
    assert calls == [(item_id, True)]  # 连发两次 true：钩子仅 1 次（done 计数 +1 不 +2）
    stored = client.portal.call(
        db.q_one, "SELECT done FROM checklist_item WHERE id = :cid AND user_id = :user_id", {"cid": item_id}
    )
    assert stored["done"] == 1
    r3 = client.patch(f"/api/v1/checklist-items/{item_id}", json={"done": False})
    assert r3.json()["done"] is False

    bad = client.patch("/api/v1/checklist-items/999", json={"done": True})
    assert bad.status_code == 404 and bad.json()["code"] == "RESOURCE_NOT_FOUND"  # #2
    nonbool = client.patch(f"/api/v1/checklist-items/{item_id}", json={"done": "yes-but-not-bool"})
    assert nonbool.status_code == 422 and nonbool.json()["code"] == "VALIDATION_ERROR"
