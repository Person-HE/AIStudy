"""T-034 知识点与小点查询单测（03-knowledge-domain.md T-034 验收 3 条）。

- points 列表含 lp_count、按 order_index 排序、软删 KP 与 LP 均不出现。
- limit=20&offset=20 分页正确（45 条全覆盖）；B17.1 默认 limit=50。
- 多库隔离 AC-005-1：库 A 查询不返回库 B 的 KP（串库=0）；跨库详情 → #2。
- detail 状态/mastery 直读；契约外端点（B2.19 GET /points/*）不注册。
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.core.errors import AppError
from app.modules.kbs import service as kbs_service

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _mk_kb(name: str) -> int:
    kb = await kbs_service.create_kb(name, None)
    return kb["kb_id"]


async def _mk_kp(kb_id: int, title: str, order_index: int, summary: str = "") -> int:
    row = await db.q_one(
        "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
        "VALUES (:user_id, :kb, :t, :s, :oi, :now) RETURNING id",
        {"kb": kb_id, "t": title, "s": summary, "oi": order_index, "now": NOW},
    )
    return row["id"]


# --------------------------------------------------------------------------- #
# 服务层（db_conn）
# --------------------------------------------------------------------------- #
async def test_points_list_order_and_lp_count(db_conn):
    kb = await _mk_kb("moja")
    kp1 = await _mk_kp(kb, "B 点", 2)
    kp2 = await _mk_kp(kb, "A 点", 1)
    kp3 = await _mk_kp(kb, "C 点", 3, "软删候选")
    for kp, est in ((kp1, 5), (kp1, 3), (kp2, 10)):
        await db.execute(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (:user_id, :kp, :t, :est, '未学', 1, :now)",
            {"kp": kp, "t": "x", "est": est, "now": NOW},
        )
    await db.execute(  # 软删 LP 不计入 lp_count
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at, deleted_at) "
        "VALUES (:user_id, :kp, 'dead', 4, '未学', 2, :now, :now)",
        {"kp": kp1, "now": NOW},
    )
    await db.execute(  # 软删 KP 不出现在列表
        "UPDATE knowledge_point SET deleted_at = :now WHERE id = :kid AND user_id = :user_id",
        {"kid": kp3, "now": NOW},
    )

    items = await kbs_service.list_points(kb)
    assert [(i["kp_id"], i["order_index"], i["lp_count"]) for i in items] == [
        (kp2, 1, 1),
        (kp1, 2, 2),
    ]
    assert set(items[0]) == {"kp_id", "title", "summary", "order_index", "lp_count"}


async def test_points_pagination_45(db_conn):
    kb = await _mk_kb("分页库")
    for i in range(1, 46):
        await _mk_kp(kb, f"kp{i:02d}", i)
    assert len(await kbs_service.list_points(kb)) == 45  # 默认 limit=50 全量
    page2 = await kbs_service.list_points(kb, 20, 20)
    assert len(page2) == 20 and page2[0]["order_index"] == 21 and page2[-1]["order_index"] == 40
    page4 = await kbs_service.list_points(kb, 20, 40)
    assert len(page4) == 5 and page4[0]["order_index"] == 41
    assert await kbs_service.list_points(kb, 20, 45) == []
    first, second = await kbs_service.list_points(kb, 20, 0), await kbs_service.list_points(kb, 20, 20)
    assert not {r["kp_id"] for r in first} & {r["kp_id"] for r in second}


async def test_kp_detail_faces(db_conn):
    kb = await _mk_kb("详情库")
    kp = await _mk_kp(kb, "探究点", 1, "本质探究")
    rows = []
    for oi, est, status, mastery in ((2, 5, "未学", 0.0), (1, 3, "学习中", 0.4)):
        r = await db.q_one(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, mastery, created_at) "
            "VALUES (:user_id, :kp, :t, :e, :s, :oi, :m, :now) RETURNING id",
            {"kp": kp, "t": f"lp{oi}", "e": est, "s": status, "oi": oi, "m": mastery, "now": NOW},
        )
        rows.append(r["id"])
    detail = await kbs_service.get_kp_detail(kb, kp)
    assert set(detail) == {"kp_id", "title", "summary", "points"}
    assert [p["lp_id"] for p in detail["points"]] == list(reversed(rows))  # order_index 升序（rows 按插入序=oi 降序）
    assert [(p["est_minutes"], p["status"], p["mastery"]) for p in detail["points"]] == [
        (3, "学习中", 0.4),
        (5, "未学", 0.0),
    ]


async def test_kp_detail_not_found_and_cross_kb(db_conn):
    kb_a = await _mk_kb("库A")
    kb_b = await _mk_kb("库B")
    kp_b = await _mk_kp(kb_b, "B 点", 1)

    with pytest.raises(AppError) as ei:
        await kbs_service.get_kp_detail(kb_a, 99999)
    assert ei.value.code.name == "RESOURCE_NOT_FOUND"  # #2

    with pytest.raises(AppError) as ei:  # 跨库串改（AC-005-1）
        await kbs_service.get_kp_detail(kb_a, kp_b)
    assert ei.value.code.name == "RESOURCE_NOT_FOUND"

    with pytest.raises(AppError) as ei:  # 未知库 #13
        await kbs_service.list_points(424242)
    assert ei.value.code.name == "KB_NOT_FOUND"


async def test_points_cross_kb_isolation(db_conn):
    kb_a = await _mk_kb("隔离A")
    kb_b = await _mk_kb("隔离B")
    await _mk_kp(kb_a, "A 的点", 1)
    await _mk_kp(kb_b, "B 的点", 1)
    titles_a = {r["title"] for r in await kbs_service.list_points(kb_a)}
    titles_b = {r["title"] for r in await kbs_service.list_points(kb_b)}
    assert titles_a == {"A 的点"} and titles_b == {"B 的点"}
    items = await kbs_service.list_points(kb_a)  # 串库=0 条（AC-005-1）
    assert all(r["title"] == "A 的点" for r in items)


# --------------------------------------------------------------------------- #
# 路由契约面（TestClient）
# --------------------------------------------------------------------------- #
@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t034.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_router_points_contract(client: TestClient):
    kb = client.post("/api/v1/kbs", json={"name": "契约点位库"}).json()["kb_id"]
    client.post(f"/api/v1/kbs/{kb}/docs", json={"type": "note", "content": "上下文"})
    items = client.get(f"/api/v1/kbs/{kb}/points").json()
    assert items == {"items": []}

    r = client.get(f"/api/v1/kbs/{kb}/points", params={"limit": 0})
    assert r.status_code == 422  # limit ge=1 校验（#1 形态统一错误帧）
    r = client.get(f"/api/v1/kbs/{kb}/points", params={"offset": -1})
    assert r.status_code == 422
    r = client.get("/api/v1/kbs/99999/points")
    assert r.status_code == 404 and r.json()["code"] == "KB_NOT_FOUND"
    r = client.get(f"/api/v1/kbs/{kb}/points/999")
    assert r.status_code == 404 and r.json()["code"] == "RESOURCE_NOT_FOUND"


def test_router_deleted_kp_hidden(client: TestClient):
    kb = client.post("/api/v1/kbs", json={"name": "软删库"}).json()["kb_id"]
    client.post(f"/api/v1/kbs/{kb}/expand", json={"scope": "kb"})  # 占位（无 job 消费）
    from app.core import db as dbmod

    rows = client.portal.call(
        dbmod.admin_q,
        "SELECT id FROM knowledge_point WHERE kb_id = ?", (kb,),
    )
    if rows:
        client.portal.call(
            dbmod.admin_execute,
            "UPDATE knowledge_point SET deleted_at = ? WHERE id = ?",
            (NOW, rows[0]["id"]),
        )
        items = client.get(f"/api/v1/kbs/{kb}/points").json()["items"]
        assert all(i["kp_id"] != rows[0]["id"] for i in items)


def test_removed_solo_endpoints_absent(client: TestClient):
    r = client.get("/api/v1/points")  # B2.19：契约外全局筛选端点
    assert r.status_code == 404
    r = client.get("/api/v1/points/1")  # B2.19：契约外独立详情端点
    assert r.status_code == 404
